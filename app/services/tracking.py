"""Continuous face detection and temporal tracking.

Frames are sampled directly from the source video with OpenCV, YuNet detects the
faces and SFace compares them with the selected profile. A small state machine
keeps the target stable across cuts and short occlusions, then the track is
smoothed so the 9:16 crop never jumps.
"""

from __future__ import annotations

import subprocess
import threading
from pathlib import Path
from typing import Any, Callable

import cv2
import numpy as np

from ..config import (
    FACE_MAX_GAP,
    FACE_MAX_JUMP,
    FACE_MATCH_THRESHOLD,
    FACE_SAMPLE_FPS,
)
from .face_engine import FaceEngineError, engine

TrackPoint = dict[str, Any]
ProgressCallback = Callable[[float], None] | None


class TrackingError(RuntimeError):
    pass


def _face_distance(center: tuple[float, float], reference: tuple[float, float]) -> float:
    return float(np.hypot(center[0] - reference[0], center[1] - reference[1]))


def _pick_face(
    image: np.ndarray,
    reference: np.ndarray | None,
    previous_center: tuple[float, float] | None,
    previous_width: float,
    last_seen: float,
    timestamp: float,
) -> dict[str, Any] | None:
    faces = engine.detect(image)
    if not faces:
        return None

    if reference is None:
        face = faces[0]
        return {
            "x": float(face.x),
            "y": float(face.y),
            "w": float(face.width),
            "h": float(face.height),
            "score": face.score,
            "similarity": None,
        }

    candidates = []
    for face in faces[:6]:
        try:
            embedding = engine.embedding(image, face)
        except FaceEngineError:
            continue
        similarity = engine.similarity(reference, embedding)
        if similarity < FACE_MATCH_THRESHOLD:
            continue
        distance = (
            _face_distance(face.center, previous_center)
            if previous_center is not None
            else 0.0
        )
        max_jump = max(previous_width * FACE_MAX_JUMP, 80.0)
        recently_seen = timestamp - last_seen < FACE_MAX_GAP
        if recently_seen and distance > max_jump:
            continue
        candidates.append(
            {
                "x": float(face.x),
                "y": float(face.y),
                "w": float(face.width),
                "h": float(face.height),
                "score": face.score,
                "similarity": similarity,
                "distance": distance,
            }
        )
    if not candidates:
        return None
    candidates.sort(
        key=lambda item: (item["similarity"], -item["distance"]),
        reverse=True,
    )
    return candidates[0]


def _keyframe_times(video_path: str | Path) -> list[float]:
    """Keyframe timestamps from the container index (no video decoding)."""
    try:
        result = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "packet=pts_time,flags",
                "-of",
                "csv=p=0",
                str(video_path),
            ],
            capture_output=True,
            text=True,
            timeout=300,
        )
    except (OSError, subprocess.SubprocessError):
        return []

    times: list[float] = []
    for line in (result.stdout or "").splitlines():
        parts = line.strip().split(",")
        if len(parts) < 2 or "K" not in parts[-1]:
            continue
        try:
            time_value = float(parts[0])
        except ValueError:
            continue
        if time_value >= 0:
            times.append(time_value)
    return times


def _build_samples(
    video_path: str | Path,
    duration: float,
    sample_fps: float,
    reference: np.ndarray | None,
    progress: ProgressCallback,
    cancel: threading.Event | None,
    keyframes: bool = False,
    window_start: float | None = None,
) -> list[TrackPoint]:
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise TrackingError("Impossible d'ouvrir la vidéo pour l'analyse du visage.")

    original_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    original_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    cap.release()
    if original_width <= 0 or original_height <= 0:
        raise TrackingError("Dimensions vidéo invalides pour l'analyse du visage.")

    # Downscale for detection speed, then scale coordinates back to original size.
    factor = min(1.0, 960.0 / max(original_width, original_height))
    detect_width = max(2, int(round(original_width * factor)))
    detect_height = max(2, int(round(original_height * factor)))
    scale_x = original_width / float(detect_width)
    scale_y = original_height / float(detect_height)

    samples: list[TrackPoint] = []
    previous_center: tuple[float, float] | None = None
    previous_width = 0.0
    last_seen = -999.0

    sample_fps = max(0.05, float(sample_fps))
    keyframe_times: list[float] | None = None
    prefixes: list[str] = []
    scale_filter = f"scale={detect_width}:{detect_height}"
    if keyframes:
        keyframe_times = _keyframe_times(video_path)
        keyframes = bool(keyframe_times)

    if keyframes and keyframe_times is not None:
        total = max(1, len(keyframe_times))
        video_filter = scale_filter
        prefixes = ["-skip_frame", "nokey"]
        output_options = ["-fps_mode", "passthrough"]
    else:
        total = max(1, int(round(max(duration, 0.1) * sample_fps)))
        video_filter = f"fps={sample_fps},{scale_filter}"
        output_options = []
        if window_start is not None:
            prefixes = [
                "-ss",
                f"{max(0.0, window_start):.3f}",
                "-t",
                f"{max(duration, 0.1):.3f}",
            ]

    frame_bytes = detect_width * detect_height * 3

    # FFmpeg decodes and scales in C; OpenCV only runs the face model on the
    # raw BGR frames streamed through the pipe.
    command = [
        "ffmpeg",
        "-hide_banner",
        "-nostdin",
        "-v",
        "error",
        *prefixes,
        "-i",
        str(video_path),
        "-vf",
        video_filter,
        "-pix_fmt",
        "bgr24",
        *output_options,
        "-f",
        "rawvideo",
        "pipe:1",
    ]
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        bufsize=frame_bytes,
        **({"creationflags": 0x08000000} if __import__("os").name == "nt" else {}),
    )

    sample_index = 0
    try:
        assert process.stdout is not None
        while True:
            if cancel is not None and cancel.is_set():
                raise TrackingError("Traitement annulé.")

            buffer = process.stdout.read(frame_bytes)
            if not buffer or len(buffer) < frame_bytes:
                break

            frame = np.frombuffer(buffer, dtype=np.uint8).reshape(
                detect_height, detect_width, 3
            )
            if keyframe_times is not None:
                timestamp = (
                    keyframe_times[sample_index]
                    if sample_index < len(keyframe_times)
                    else duration * sample_index / total
                )
            else:
                timestamp = (window_start or 0.0) + sample_index / sample_fps
            sample_index += 1

            try:
                chosen = _pick_face(
                    frame,
                    reference,
                    previous_center,
                    previous_width,
                    last_seen,
                    timestamp,
                )
            except FaceEngineError as error:
                raise TrackingError(str(error)) from error

            if chosen is not None:
                chosen = {
                    **chosen,
                    "x": chosen["x"] * scale_x,
                    "y": chosen["y"] * scale_y,
                    "w": chosen["w"] * scale_x,
                    "h": chosen["h"] * scale_y,
                }
                previous_center = (
                    chosen["x"] + chosen["w"] / 2,
                    chosen["y"] + chosen["h"] / 2,
                )
                previous_width = chosen["w"]
                last_seen = timestamp
                samples.append({"t": round(timestamp, 3), "found": True, **chosen})
            else:
                samples.append({"t": round(timestamp, 3), "found": False})

            if progress is not None and (sample_index % 5 == 0 or sample_index >= total):
                progress(min(1.0, sample_index / total))
    finally:
        if process.stdout is not None:
            process.stdout.close()
        if process.poll() is None:
            process.kill()
        process.wait()

    if progress is not None:
        progress(1.0)

    return samples


def _smooth(values: np.ndarray, window: int) -> np.ndarray:
    if len(values) < 3:
        return values
    window = max(3, min(window, len(values) // 2 * 2 + 1))
    kernel = np.ones(window, dtype=np.float32) / window
    padded = np.pad(values, (window // 2, window // 2), mode="edge")
    return np.convolve(padded, kernel, mode="valid")


def build_dense_track(
    samples: list[TrackPoint],
    duration: float,
    interval: float = 0.5,
    max_gap: float | None = None,
) -> list[TrackPoint]:
    """Interpolate the sparse detections on a regular grid with gap fallback."""
    gap_limit = FACE_MAX_GAP if max_gap is None else float(max_gap)
    found = [sample for sample in samples if sample.get("found")]
    grid_times = np.arange(0.0, max(duration, interval), interval)
    if not found:
        return [
            {"t": round(float(t), 3), "found": False, "cx": None, "cy": None}
            for t in grid_times
        ]

    times = np.asarray([sample["t"] for sample in found], dtype=np.float64)
    centers_x = np.asarray([sample["x"] + sample["w"] / 2 for sample in found])
    centers_y = np.asarray([sample["y"] + sample["h"] / 2 for sample in found])
    widths = np.asarray([sample["w"] for sample in found])
    heights = np.asarray([sample["h"] for sample in found])

    dense: list[TrackPoint] = []
    last_x = last_y = last_w = last_h = None
    last_time = -999.0
    for t in grid_times:
        position = int(np.searchsorted(times, t))
        left = position - 1
        right = position
        inside = (
            0 <= left < len(times)
            and 0 <= right < len(times)
            and times[right] - times[left] <= gap_limit
            and t - times[left] <= gap_limit
        )
        if inside:
            span = times[right] - times[left] or 1.0
            ratio = float(np.clip((t - times[left]) / span, 0.0, 1.0))
            cx = centers_x[left] + (centers_x[right] - centers_x[left]) * ratio
            cy = centers_y[left] + (centers_y[right] - centers_y[left]) * ratio
            width = widths[left] + (widths[right] - widths[left]) * ratio
            height = heights[left] + (heights[right] - heights[left]) * ratio
            dense.append(
                {"t": round(float(t), 3), "found": True, "cx": float(cx), "cy": float(cy),
                 "w": float(width), "h": float(height)}
            )
            last_x, last_y, last_w, last_h, last_time = cx, cy, width, height, t
            continue

        # Bridge a short hole with the last known position, then fall back to
        # the centre of the frame so the crop never freezes off-screen.
        if last_x is not None and t - last_time <= gap_limit:
            dense.append(
                {"t": round(float(t), 3), "found": False, "cx": last_x, "cy": last_y,
                 "w": last_w, "h": last_h, "fallback": True}
            )
        else:
            dense.append(
                {"t": round(float(t), 3), "found": False, "cx": None, "cy": None}
            )
    return dense


def smooth_track(
    track: list[TrackPoint],
    frame_width: int,
    frame_height: int,
    max_speed: float = 0.35,
    deadband: float = 2.5,
) -> list[TrackPoint]:
    """Smooth centres, clamp the pan speed and remove micro-jitter."""
    valid = [point for point in track if point.get("cx") is not None]
    if not valid:
        return track

    xs = np.asarray([point["cx"] for point in valid], dtype=np.float32)
    ys = np.asarray([point["cy"] for point in valid], dtype=np.float32)
    xs = _smooth(xs, 5)
    ys = _smooth(ys, 5)

    interval = (
        track[1]["t"] - track[0]["t"] if len(track) > 1 else 0.5
    )
    max_step = max(4.0, frame_width * max_speed * interval)

    previous_x = float(xs[0])
    previous_y = float(ys[0])
    iterator = iter(range(len(valid)))
    for point in track:
        if point.get("cx") is None:
            continue
        index = next(iterator)
        target_x = float(xs[index])
        target_y = float(ys[index])
        delta_x = np.clip(target_x - previous_x, -max_step, max_step)
        delta_y = np.clip(target_y - previous_y, -max_step, max_step)
        if abs(delta_x) < deadband and abs(delta_y) < deadband:
            point["cx"], point["cy"] = previous_x, previous_y
        else:
            previous_x += float(delta_x)
            previous_y += float(delta_y)
            point["cx"], point["cy"] = previous_x, previous_y
    return track


def track_video(
    video_path: str | Path,
    duration: float,
    reference: np.ndarray | None,
    tmp_dir: str | Path,
    progress: ProgressCallback = None,
    cancel: threading.Event | None = None,
    sample_fps: float = FACE_SAMPLE_FPS,
    keyframes: bool = False,
) -> list[TrackPoint]:
    try:
        return _build_samples(
            video_path,
            duration=duration,
            sample_fps=sample_fps,
            reference=reference,
            progress=progress,
            cancel=cancel,
            keyframes=keyframes,
        )
    except TrackingError:
        raise
    except Exception as error:
        raise TrackingError(f"Analyse vidéo impossible : {error}") from error


def track_window(
    video_path: str | Path,
    start: float,
    end: float,
    reference: np.ndarray | None,
    sample_fps: float = 2.0,
    cancel: threading.Event | None = None,
) -> list[TrackPoint]:
    """High-resolution tracking inside one clip, used before rendering."""
    start = max(0.0, float(start))
    end = max(start + 0.1, float(end))
    try:
        samples = _build_samples(
            video_path,
            duration=end - start,
            sample_fps=sample_fps,
            reference=reference,
            progress=None,
            cancel=cancel,
            window_start=start,
        )
    except TrackingError:
        raise
    except Exception as error:
        raise TrackingError(f"Analyse vidéo impossible : {error}") from error
    # Make the timestamps relative to the clip so the crop animation starts at 0.
    return [{**sample, "t": round(max(0.0, sample["t"] - start), 3)} for sample in samples]


def coverage(track: list[TrackPoint], start: float, end: float) -> float:
    window = [point for point in track if start <= point["t"] <= end]
    if not window:
        return 0.0
    return sum(1 for point in window if point.get("found")) / len(window)


def clip_track(
    track: list[TrackPoint], start: float, end: float
) -> list[TrackPoint]:
    window = [
        {**point, "t": round(point["t"] - start, 3)}
        for point in track
        if start <= point["t"] <= end
    ]
    if not window:
        return []
    while window[0]["t"] > 0:
        window.insert(0, {**window[0], "t": 0.0})
        break
    return window
