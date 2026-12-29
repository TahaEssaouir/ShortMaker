"""Smart video compression module mounted on the ShortMaker API.

Sessions and jobs live in memory only; files are temporary.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import APIRouter

from app.compressor.config import settings
from app.compressor.routes import analyze, compress, download, upload
from app.compressor.services import ffmpeg_service
from app.compressor.services.storage_service import prepare_storage, registry
from app.compressor.utils.file_utils import free_space

logger = logging.getLogger("shortmaker.compressor")

router = APIRouter()
router.include_router(upload.router)
router.include_router(analyze.router)
router.include_router(compress.router)
router.include_router(download.router)


@router.get("/api/compressor/system", tags=["compressor"])
async def system() -> dict:
    caps = ffmpeg_service.capabilities
    return {
        "ready": caps.ready,
        "ffmpeg_version": caps.ffmpeg_version,
        "software_encoders": caps.software,
        "hardware_encoders": [
            {"name": h.name, "vendor": h.vendor, "codec": h.codec, "supports_10bit": h.supports_10bit}
            for h in caps.hardware
        ],
        "vmaf": caps.has_vmaf,
        "ssim": caps.has_ssim,
        "free_space": free_space(settings.storage_dir),
        "max_concurrent_jobs": settings.max_concurrent_jobs,
        "chunk_size": settings.chunk_size,
        "max_upload_size": settings.max_upload_size,
        "active_jobs": sum(1 for j in registry.jobs.values() if j.is_active),
    }


async def _cleanup_loop() -> None:
    while True:
        await asyncio.sleep(settings.cleanup_interval_seconds)
        try:
            await asyncio.to_thread(registry.cleanup_expired)
        except Exception:  # noqa: BLE001 - the loop must survive
            logger.exception("Nettoyage périodique en échec")


@asynccontextmanager
async def compressor_lifespan():
    prepare_storage()
    detection = asyncio.create_task(asyncio.to_thread(ffmpeg_service.refresh_capabilities))
    cleanup = asyncio.create_task(_cleanup_loop())
    try:
        yield
    finally:
        cleanup.cancel()
        detection.cancel()
        for job in list(registry.jobs.values()):
            job.cancel()
