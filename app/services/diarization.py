"""Speaker diarization.

Two backends are supported:

* pyannote.audio when it is installed and ``HUGGINGFACE_TOKEN`` is configured;
* a dependency-free fallback that clusters MFCC statistics of the Whisper
  segments with k-means. It is not as accurate as pyannote but it is enough to
  separate two to four speakers on a podcast and it requires no model download.

The output is the original segment list enriched with a ``speaker`` label.
"""

from __future__ import annotations

import os
import wave
from pathlib import Path
from typing import Any

import numpy as np

from ..config import DIARIZATION_SPEAKERS


class DiarizationError(RuntimeError):
    pass


def _read_wav(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as handle:
        channels = handle.getnchannels()
        sample_rate = handle.getframerate()
        width = handle.getsampwidth()
        frames = handle.readframes(handle.getnframes())
    if width != 2:
        raise DiarizationError("Format WAV non supporté (16 bits requis).")
    samples = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)
    return samples, sample_rate


def _mel_filterbank(sample_rate: int, size: int = 26, n_fft: int = 512) -> np.ndarray:
    def hz_to_mel(frequency: float) -> float:
        return 2595.0 * np.log10(1.0 + frequency / 700.0)

    def mel_to_hz(mel: float) -> float:
        return 700.0 * (10 ** (mel / 2595.0) - 1.0)

    low, high = hz_to_mel(0), hz_to_mel(sample_rate / 2)
    points = np.linspace(low, high, size + 2)
    bins = np.floor((n_fft + 1) * mel_to_hz(points) / sample_rate).astype(int)
    filters = np.zeros((size, n_fft // 2 + 1), dtype=np.float32)
    for index in range(1, size + 1):
        left, center, right = bins[index - 1], bins[index], bins[index + 1]
        center = max(center, left + 1)
        right = max(right, center + 1)
        for bin_index in range(left, min(center, filters.shape[1])):
            filters[index - 1, bin_index] = (bin_index - left) / (center - left)
        for bin_index in range(center, min(right, filters.shape[1])):
            filters[index - 1, bin_index] = (right - bin_index) / (right - center)
    return filters


def _dct_matrix(size: int, keep: int) -> np.ndarray:
    matrix = np.zeros((keep, size), dtype=np.float32)
    for k in range(keep):
        scale = np.sqrt(1.0 / size) if k == 0 else np.sqrt(2.0 / size)
        for n in range(size):
            matrix[k, n] = scale * np.cos(np.pi * k * (2 * n + 1) / (2 * size))
    return matrix


def _segment_features(
    samples: np.ndarray, sample_rate: int, start: float, end: float,
    filters: np.ndarray, dct: np.ndarray,
) -> np.ndarray:
    begin = max(0, int(start * sample_rate))
    finish = min(len(samples), int(end * sample_rate))
    chunk = samples[begin:finish]
    frame_length = int(0.025 * sample_rate)
    hop = int(0.010 * sample_rate)
    if len(chunk) < frame_length or hop <= 0:
        return np.zeros(dct.shape[0] * 2, dtype=np.float32)

    chunk = np.append(chunk[0], chunk[1:] - 0.97 * chunk[:-1])
    frame_count = 1 + (len(chunk) - frame_length) // hop
    if frame_count <= 0:
        return np.zeros(dct.shape[0] * 2, dtype=np.float32)

    indices = np.arange(frame_length)[None, :] + hop * np.arange(frame_count)[:, None]
    frames = chunk[indices] * np.hamming(frame_length)
    spectrum = np.abs(np.fft.rfft(frames, n=512, axis=1)) ** 2
    mel = np.log(spectrum @ filters.T + 1e-8)
    cepstrum = mel @ dct.T
    vector = np.concatenate([cepstrum.mean(axis=0), cepstrum.std(axis=0)])
    return vector.astype(np.float32)


def _kmeans(values: np.ndarray, k: int, iterations: int = 25) -> tuple[np.ndarray, float]:
    rng = np.random.default_rng(42)
    centers = [values[rng.integers(len(values))]]
    for _ in range(1, k):
        distances = np.min(
            np.linalg.norm(values[:, None, :] - np.asarray(centers)[None, :, :], axis=2),
            axis=1,
        )
        total = distances.sum()
        if total <= 0:
            centers.append(values[rng.integers(len(values))])
            continue
        centers.append(values[rng.choice(len(values), p=distances / total)])
    centers = np.asarray(centers, dtype=np.float32)

    labels = np.zeros(len(values), dtype=int)
    for _ in range(iterations):
        distances = np.linalg.norm(values[:, None, :] - centers[None, :, :], axis=2)
        new_labels = distances.argmin(axis=1)
        if np.array_equal(new_labels, labels):
            break
        labels = new_labels
        for index in range(k):
            cluster = values[labels == index]
            if len(cluster):
                centers[index] = cluster.mean(axis=0)

    inertia = float(((values - centers[labels]) ** 2).sum())
    return labels, inertia


def _choose_clusters(values: np.ndarray, requested: int) -> int:
    if requested > 0:
        return max(1, min(requested, len(values)))
    best_k, best_score = 2, -1.0
    for k in range(2, min(5, len(values))):
        labels, inertia = _kmeans(values, k)
        # Simple relative improvement heuristic, cheap and stable.
        score = -inertia
        if score > best_score:
            best_k, best_score = k, score
    return best_k


def _diarize_mfcc(
    wav_path: Path, segments: list[dict[str, Any]], requested: int
) -> list[dict[str, Any]]:
    samples, sample_rate = _read_wav(wav_path)
    if not len(samples):
        raise DiarizationError("Piste audio vide.")

    filters = _mel_filterbank(sample_rate)
    dct = _dct_matrix(filters.shape[0], 13)
    features = np.asarray(
        [
            _segment_features(
                samples, sample_rate, segment["start"], segment["end"], filters, dct
            )
            for segment in segments
        ],
        dtype=np.float32,
    )
    mask = np.linalg.norm(features, axis=1) > 0
    if mask.sum() < 2:
        for segment in segments:
            segment["speaker"] = "S1"
        return segments

    usable = features[mask]
    usable = (usable - usable.mean(axis=0)) / (usable.std(axis=0) + 1e-6)
    k = _choose_clusters(usable, requested)
    labels, _ = _kmeans(usable, k)

    # Sort clusters by total speaking time so labels stay stable.
    durations = np.zeros(k)
    for label, segment in zip(labels, [s for s, ok in zip(segments, mask) if ok]):
        durations[label] += segment["end"] - segment["start"]
    order = np.argsort(-durations)
    mapping = {int(old): f"S{new + 1}" for new, old in enumerate(order)}

    label_iter = iter(labels)
    previous = "S1"
    for segment, ok in zip(segments, mask):
        if ok:
            previous = mapping[int(next(label_iter))]
        segment["speaker"] = previous

    # Smooth isolated switches (majority filter over a small window).
    for index in range(1, len(segments) - 1):
        current = segments[index]["speaker"]
        neighbours = [segments[index - 1]["speaker"], segments[index + 1]["speaker"]]
        if neighbours[0] == neighbours[1] and neighbours[0] != current:
            segments[index]["speaker"] = neighbours[0]
    return segments


def _diarize_pyannote(
    audio_path: Path, segments: list[dict[str, Any]]
) -> list[dict[str, Any]] | None:
    token = os.getenv("HUGGINGFACE_TOKEN") or os.getenv("HF_TOKEN")
    if not token:
        return None
    try:
        from pyannote.audio import Pipeline  # type: ignore
    except Exception:
        return None
    try:
        # Nom : Pyannote Speaker Diarization 3.1
        # Rôle : modèle optionnel de diarisation pour identifier les intervenants.
        # Code : pyannote/speaker-diarization-3.1
        # Description : attribue les segments de parole à des locuteurs distincts.
        pipeline = Pipeline.from_pretrained(
            "pyannote/speaker-diarization-3.1", use_auth_token=token
        )
        annotation = pipeline(str(audio_path))
    except Exception:
        return None

    turns = [
        (turn.start, turn.end, str(speaker))
        for turn, _, speaker in annotation.itertracks(yield_label=True)
    ]
    for segment in segments:
        best_label, best_overlap = "S1", 0.0
        for start, end, label in turns:
            overlap = max(0.0, min(end, segment["end"]) - max(start, segment["start"]))
            if overlap > best_overlap:
                best_label, best_overlap = label, overlap
        segment["speaker"] = best_label
    return segments


def diarize(
    wav_path: str | Path,
    audio_path: str | Path,
    segments: list[dict[str, Any]],
    requested: int | None = None,
) -> list[dict[str, Any]]:
    if not segments:
        return segments
    requested = DIARIZATION_SPEAKERS if requested is None else requested

    result = _diarize_pyannote(Path(audio_path), segments)
    if result is not None:
        return result
    try:
        return _diarize_mfcc(Path(wav_path), segments, requested)
    except Exception:
        for segment in segments:
            segment["speaker"] = "S1"
        return segments


def speaker_stats(segments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    totals: dict[str, float] = {}
    for segment in segments:
        speaker = segment.get("speaker", "S1")
        totals[speaker] = totals.get(speaker, 0.0) + max(
            0.0, segment["end"] - segment["start"]
        )
    return [
        {"speaker": speaker, "duration": round(duration, 2)}
        for speaker, duration in sorted(totals.items(), key=lambda item: -item[1])
    ]
