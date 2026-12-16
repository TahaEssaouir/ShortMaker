"""Transcription through Groq Whisper with Cloudflare Workers AI fallback."""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from typing import Any, Callable

import requests
from groq import Groq

from ..config import (
    CLOUDFLARE_ACCOUNT_ID,
    CLOUDFLARE_API_TOKEN,
    CLOUDFLARE_WHISPER_MODEL,
    GROQ_API_KEY,
    GROQ_TRANSCRIPTION_MODEL,
    PROVIDER_MAX_ATTEMPTS,
    PROVIDER_RETRY_BASE_DELAY,
    PROVIDER_TIMEOUT_SECONDS,
)
from .providers import (
    ProviderChain,
    ProviderChainError,
    ProviderError,
    response_detail,
)

logger = logging.getLogger("shortmaker.transcription")

MAX_GROQ_BYTES = 24 * 1024 * 1024
MAX_TRANSCRIPTION_BYTES = MAX_GROQ_BYTES
CHUNK_SECONDS = 1500


class TranscriptionError(RuntimeError):
    pass


def _client() -> Groq:
    if not GROQ_API_KEY:
        raise TranscriptionError(
            "GROQ_API_KEY est absente du fichier .env. Ajoutez votre clé Groq "
            "puis redémarrez le serveur."
        )
    return Groq(api_key=GROQ_API_KEY)


def _call_whisper(
    client: Groq, audio_path: Path, offset: float
) -> list[dict[str, Any]]:
    with open(audio_path, "rb") as handle:
        transcription = client.audio.transcriptions.create(
            file=(audio_path.name, handle.read()),
            model=GROQ_TRANSCRIPTION_MODEL,
            response_format="verbose_json",
        )

    if isinstance(transcription, dict):
        raw_segments = transcription.get("segments", [])
    else:
        raw_segments = getattr(transcription, "segments", [])

    segments: list[dict[str, Any]] = []
    for segment in raw_segments or []:
        start = segment.get("start", 0) if isinstance(segment, dict) else getattr(segment, "start", 0)
        end = segment.get("end", 0) if isinstance(segment, dict) else getattr(segment, "end", 0)
        text = segment.get("text", "") if isinstance(segment, dict) else getattr(segment, "text", "")
        text = str(text).strip()
        if not text:
            continue
        segments.append(
            {
                "start": round(float(start) + offset, 3),
                "end": round(float(end) + offset, 3),
                "text": text,
            }
        )
    return segments


def _join_words(words: list[tuple[float, float, str]]) -> str:
    result = ""
    for _, _, token in words:
        if not result:
            result = token
        elif token[0] in ".,!?;:%)]}»”’'" or token.startswith("'"):
            result += token
        else:
            result += " " + token
    return result.strip()


def _segments_from_cloudflare(
    words: list[dict[str, Any]] | None,
    text: str,
    offset: float,
    duration: float,
) -> list[dict[str, Any]]:
    """Convert Cloudflare's word timings to the pipeline's segment format."""
    entries: list[tuple[float, float, str]] = []
    for item in words or []:
        if not isinstance(item, dict):
            continue
        token = str(item.get("word", "")).strip()
        if not token:
            continue
        try:
            start = float(item.get("start", 0))
            end = float(item.get("end", start))
        except (TypeError, ValueError):
            continue
        entries.append((start, max(start, end), token))

    if not entries:
        if not text.strip():
            return []
        return [
            {
                "start": round(offset, 3),
                "end": round(offset + max(duration, 0.1), 3),
                "text": text.strip(),
            }
        ]

    segments: list[dict[str, Any]] = []
    current: list[tuple[float, float, str]] = []

    def flush() -> None:
        if not current:
            return
        segments.append(
            {
                "start": round(offset + current[0][0], 3),
                "end": round(offset + current[-1][1], 3),
                "text": _join_words(current),
            }
        )
        current.clear()

    for start, end, token in entries:
        if current:
            previous_end = current[-1][1]
            previous_token = current[-1][2]
            if (
                start - previous_end > 1.0
                or len(current) >= 40
                or (
                    len(current) >= 8
                    and previous_token.rstrip().endswith((".", "!", "?", "…"))
                )
            ):
                flush()
        current.append((start, end, token))
    flush()
    return segments


def _call_cloudflare(
    audio_path: Path, offset: float, duration: float
) -> list[dict[str, Any]]:
    if not CLOUDFLARE_ACCOUNT_ID or not CLOUDFLARE_API_TOKEN:
        raise ProviderError(
            "cloudflare",
            "CLOUDFLARE_ACCOUNT_ID ou CLOUDFLARE_API_TOKEN absente",
            retryable=False,
        )

    url = (
        "https://api.cloudflare.com/client/v4/accounts/"
        f"{CLOUDFLARE_ACCOUNT_ID}/ai/run/{CLOUDFLARE_WHISPER_MODEL}"
    )
    headers = {
        "Authorization": f"Bearer {CLOUDFLARE_API_TOKEN}",
        "Content-Type": "application/octet-stream",
    }

    try:
        response = requests.post(
            url,
            headers=headers,
            data=audio_path.read_bytes(),
            timeout=PROVIDER_TIMEOUT_SECONDS,
        )
    except requests.Timeout as error:
        raise ProviderError(
            "cloudflare",
            f"délai dépassé ({PROVIDER_TIMEOUT_SECONDS:.0f} s)",
            retryable=True,
            cause=error,
        ) from error
    except requests.RequestException as error:
        raise ProviderError(
            "cloudflare",
            f"erreur réseau : {error}",
            retryable=True,
            cause=error,
        ) from error

    if response.status_code >= 400:
        raise ProviderError(
            "cloudflare",
            f"HTTP {response.status_code} : {response_detail(response)}",
            status=response.status_code,
        )

    try:
        payload = response.json()
    except ValueError as error:
        raise ProviderError(
            "cloudflare",
            "réponse non JSON",
            retryable=False,
            status=response.status_code,
            cause=error,
        ) from error

    if not isinstance(payload, dict):
        raise ProviderError(
            "cloudflare", "réponse JSON inattendue", retryable=False
        )
    errors = payload.get("errors") or []
    if payload.get("success") is False or errors:
        detail = payload.get("error") or errors or "réponse en échec"
        raise ProviderError(
            "cloudflare",
            f"réponse en échec : {detail}",
            retryable=False,
            status=response.status_code,
        )

    result = payload.get("result") or {}
    if not isinstance(result, dict):
        raise ProviderError(
            "cloudflare", "champ 'result' invalide", retryable=False
        )

    text = str(result.get("text") or "").strip()
    words = result.get("words") or []
    if not isinstance(words, list):
        words = []
    return _segments_from_cloudflare(words, text, offset, duration)


def _transcription_providers() -> list[tuple[str, Callable[..., list[dict[str, Any]]]]]:
    providers: list[tuple[str, Callable[..., list[dict[str, Any]]]]] = []

    if GROQ_API_KEY:
        client = _client()
        providers.append(
            (
                "groq",
                lambda path, offset, duration: _call_whisper(
                    client, path, offset
                ),
            )
        )
    else:
        logger.info(
            "Transcription: Groq non configuré (GROQ_API_KEY absente)."
        )

    if CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN:
        providers.append(("cloudflare", _call_cloudflare))
    else:
        logger.info(
            "Transcription: Cloudflare non configuré "
            "(CLOUDFLARE_ACCOUNT_ID/CLOUDFLARE_API_TOKEN absents)."
        )

    return providers


def _audio_duration(path: Path) -> float:
    from .media import probe_duration

    return probe_duration(path)


def _split_audio(audio_path: Path, tmp_dir: Path) -> list[Path]:
    pattern = tmp_dir / "chunk_%03d.mp3"
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(audio_path),
            "-f",
            "segment",
            "-segment_time",
            str(CHUNK_SECONDS),
            "-c",
            "copy",
            str(pattern),
        ],
        check=True,
        capture_output=True,
    )
    return sorted(tmp_dir.glob("chunk_*.mp3"))


def transcribe(audio_path: str | Path, tmp_dir: str | Path) -> list[dict[str, Any]]:
    audio_path = Path(audio_path)
    tmp_dir = Path(tmp_dir)
    if not audio_path.exists():
        raise TranscriptionError("Fichier audio introuvable.")

    providers = _transcription_providers()
    if not providers:
        raise TranscriptionError(
            "Aucun fournisseur de transcription configuré. Renseignez "
            "GROQ_API_KEY ou CLOUDFLARE_ACCOUNT_ID/CLOUDFLARE_API_TOKEN."
        )

    chain = ProviderChain(
        providers,
        operation="Transcription",
        logger=logger,
        attempts=PROVIDER_MAX_ATTEMPTS,
        base_delay=PROVIDER_RETRY_BASE_DELAY,
    )

    try:
        if audio_path.stat().st_size <= MAX_TRANSCRIPTION_BYTES:
            return chain.call(audio_path, 0.0, _audio_duration(audio_path))

        chunks = _split_audio(audio_path, tmp_dir)
        if not chunks:
            raise TranscriptionError("Impossible de découper l'audio pour la transcription.")

        segments: list[dict[str, Any]] = []
        offset = 0.0
        for chunk in chunks:
            duration = _audio_duration(chunk)
            try:
                chunk_segments = chain.call(chunk, offset, duration)
            finally:
                chunk.unlink(missing_ok=True)
            segments.extend(chunk_segments)
            offset += duration
        return segments
    except ProviderChainError as error:
        raise TranscriptionError(f"Échec de la transcription : {error}") from error
    except TranscriptionError:
        raise
    except Exception as error:  # pragma: no cover - network dependent
        raise TranscriptionError(f"Échec de la transcription Whisper : {error}") from error
