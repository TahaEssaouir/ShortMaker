"""Configuration of the video compression module."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from app.config import DATA_DIR, MAX_UPLOAD_BYTES

GiB = 1024**3
MiB = 1024**2

# Hugging Face Spaces set SPACE_ID. Their free hardware has few CPU cores and
# an ephemeral disk whose real quota is far below what the filesystem reports.
ON_SPACE = bool(os.getenv("SPACE_ID"))


def _env_int(name: str, default: int) -> int:
    value = os.getenv(name)
    return int(value) if value else default


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if not value:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    storage_dir: Path = field(
        default_factory=lambda: Path(os.getenv("SHORTMAKER_COMPRESSOR_DIR") or DATA_DIR / "compressor").resolve()
    )
    ffmpeg_bin: str = os.getenv("FFMPEG_BINARY", "ffmpeg")
    ffprobe_bin: str = os.getenv("FFPROBE_BINARY", "ffprobe")

    # Same chunking as the studio uploads, proven on the hosted API.
    chunk_size: int = _env_int("SHORTMAKER_COMPRESSOR_CHUNK_SIZE", 8 * MiB)
    max_chunk_size: int = max(16 * MiB, _env_int("SHORTMAKER_COMPRESSOR_CHUNK_SIZE", 8 * MiB))
    max_upload_size: int = _env_int("SHORTMAKER_COMPRESSOR_MAX_UPLOAD_MB", MAX_UPLOAD_BYTES // MiB) * MiB
    # 0 means no limit other than the free disk space.
    storage_budget: int = _env_int("SHORTMAKER_COMPRESSOR_BUDGET_MB", 35 * 1024 if ON_SPACE else 0) * MiB
    max_sessions: int = _env_int("SHORTMAKER_COMPRESSOR_MAX_SESSIONS", 12 if ON_SPACE else 50)

    max_concurrent_jobs: int = _env_int("SHORTMAKER_COMPRESSOR_JOBS", 1)
    session_ttl_seconds: int = _env_int("SHORTMAKER_COMPRESSOR_TTL", 2 * 3600 if ON_SPACE else 6 * 3600)
    export_ttl_after_download_seconds: int = _env_int("SHORTMAKER_COMPRESSOR_EXPORT_TTL", 30 * 60)
    cleanup_interval_seconds: int = 300

    # Encoding is aborted if free space drops below this margin.
    disk_safety_margin: int = _env_int("SHORTMAKER_COMPRESSOR_DISK_MARGIN_MB", 1024) * MiB

    # Faster default presets for small servers.
    low_cpu: bool = _env_bool("SHORTMAKER_COMPRESSOR_LOW_CPU", ON_SPACE)
    # ZeroGPU only exposes the GPU inside decorated functions.
    probe_hardware: bool = _env_bool("SHORTMAKER_COMPRESSOR_HARDWARE", not ON_SPACE)

    allowed_extensions: frozenset[str] = frozenset(
        {".mp4", ".mov", ".mxf", ".m4v", ".mts", ".m2ts", ".avi", ".mkv", ".webm"}
    )
    # Formats FFmpeg cannot decode: rejected before the upload starts.
    unsupported_extensions: dict[str, str] = field(
        default_factory=lambda: {
            ".crm": "Cinema RAW Light (.CRM) n'est pas décodable par FFmpeg. "
            "Exportez d'abord la séquence depuis Canon RAW Development ou DaVinci Resolve (ProRes, XF-AVC…).",
            ".cr3": "Les fichiers .CR3 sont des photos RAW, pas des vidéos.",
        }
    )

    @property
    def uploads_dir(self) -> Path:
        return self.storage_dir / "uploads"

    @property
    def processing_dir(self) -> Path:
        return self.storage_dir / "processing"

    @property
    def exports_dir(self) -> Path:
        return self.storage_dir / "exports"


settings = Settings()
