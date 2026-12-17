"""Health, engine status and frontend configuration."""

from __future__ import annotations

import shutil
import subprocess

from fastapi import APIRouter

from ..config import (
    CLOUDFLARE_ACCOUNT_ID,
    CLOUDFLARE_API_TOKEN,
    FACE_MATCH_THRESHOLD,
    GEMINI_API_KEY,
    GROQ_API_KEY,
    MAX_HIGHLIGHTS,
    MAX_UPLOAD_BYTES,
    OPENROUTER_API_KEY,
    OUTPUT_DIR,
    QUALITY_PRESETS,
    SFACE_PATH,
    YUNET_PATH,
)
from ..services.face_engine import engine

router = APIRouter(prefix="/api/system", tags=["system"])


def _ffmpeg_version() -> str | None:
    try:
        completed = subprocess.run(
            ["ffmpeg", "-version"],
            capture_output=True,
            timeout=10,
        )
    except Exception:
        return None
    first = completed.stdout.decode("utf-8", errors="replace").splitlines()
    return first[0] if first else None


@router.get("/status")
def status() -> dict:
    ffmpeg = _ffmpeg_version()
    groq_ready = bool(GROQ_API_KEY)
    cloudflare_ready = bool(CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN)
    openrouter_ready = bool(OPENROUTER_API_KEY)
    gemini_ready = bool(GEMINI_API_KEY)
    transcription_ready = groq_ready or cloudflare_ready
    analysis_ready = openrouter_ready or gemini_ready
    engine_ready = engine.ready
    models_present = YUNET_PATH.exists() and SFACE_PATH.exists()
    free_space = shutil.disk_usage(OUTPUT_DIR).free

    return {
        "engine": {
            "ready": engine_ready,
            "models_present": models_present,
            "error": engine.error,
            "threshold": FACE_MATCH_THRESHOLD,
        },
        "services": {
            "ffmpeg": bool(ffmpeg),
            "ffmpeg_version": ffmpeg,
            "groq": groq_ready,
            "cloudflare": cloudflare_ready,
            "openrouter": openrouter_ready,
            "gemini": gemini_ready,
        },
        "storage": {
            "output_dir": str(OUTPUT_DIR),
            "free_bytes": free_space,
        },
        "operational": bool(ffmpeg and transcription_ready and analysis_ready),
    }


@router.get("/config")
def configuration() -> dict:
    return {
        "counts": sorted(MAX_HIGHLIGHTS),
        "qualities": [
            {"id": key, "label": key.capitalize(), "width": value["width"], "height": value["height"]}
            for key, value in QUALITY_PRESETS.items()
        ],
        "subtitle_styles": [
            {"id": "bold", "label": "Bold"},
            {"id": "minimal", "label": "Minimal"},
            {"id": "neon", "label": "Neon"},
            {"id": "none", "label": "Sans sous-titres"},
        ],
        "format": "9:16",
        "max_upload_bytes": MAX_UPLOAD_BYTES,
    }
