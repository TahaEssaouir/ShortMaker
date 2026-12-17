"""Generation jobs API: upload, progress, results and downloads.

Jobs are stored in memory only (no database persistence).
"""

from __future__ import annotations

import asyncio
import logging
import os
import shutil
import time
import uuid
from pathlib import Path

from fastapi import (
    APIRouter,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .. import db
from ..config import (
    MAX_HIGHLIGHTS,
    MAX_UPLOAD_BYTES,
    OUTPUT_DIR,
    SUBTITLE_STYLES,
    TMP_DIR,
)
from ..services import jobs as job_service
from ..services.media import MediaError, probe_video

router = APIRouter(tags=["jobs"])
logger = logging.getLogger("shortmaker.jobs")

ALLOWED_EXTENSIONS = {".mp4", ".mov", ".m4v", ".mkv", ".webm"}
ALLOWED_QUALITIES = {"draft", "standard", "high"}
TERMINAL_STATUSES = {"completed", "failed"}
CHUNK_BYTES = 8 * 1024 * 1024
UPLOAD_IDLE_SECONDS = 12 * 60 * 60
MAX_OPEN_UPLOADS = 3
_uploads: dict[str, dict] = {}


class UploadStart(BaseModel):
    filename: str = Field(min_length=1, max_length=240)
    size: int = Field(gt=0)


def _upload_limit_label() -> str:
    megabytes = MAX_UPLOAD_BYTES // (1024 * 1024)
    if megabytes >= 1024 and megabytes % 1024 == 0:
        return f"{megabytes // 1024} Go"
    return f"{megabytes} Mo"


def _job_payload(job: dict) -> dict:
    result = job.get("result")
    return {
        "id": job["id"],
        "filename": job["filename"],
        "status": job["status"],
        "stage": job["stage"],
        "progress": job["progress"],
        "message": job["message"],
        "mode": job["mode"],
        "options": job["options"],
        "error": job["error"],
        "created_at": job["created_at"],
        "updated_at": job["updated_at"],
        "stages": job_service.stages_for(job),
        "result": result,
    }


def _video_suffix(filename: str) -> tuple[str, str]:
    safe_name = Path(filename or "video.mp4").name
    suffix = Path(safe_name).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Format non supporté. Importez un fichier MP4, MOV, MKV ou WebM.",
        )
    return safe_name, suffix


def _validate_job_options(
    mode: str,
    profile_id: str | None,
    count: int,
    subtitle_style: str,
    quality: str,
) -> None:
    if mode not in {"auto", "face"}:
        raise HTTPException(status_code=400, detail="Mode de ciblage invalide.")
    if mode == "face" and not profile_id:
        raise HTTPException(
            status_code=400, detail="Sélectionnez un profil de visage pour le mode ciblé."
        )
    if mode == "face" and not db.get_profile(profile_id or ""):
        raise HTTPException(status_code=404, detail="Profil de visage introuvable.")
    if count not in MAX_HIGHLIGHTS:
        raise HTTPException(status_code=400, detail="Choisissez 3, 5, 10 ou 20 Shorts.")
    if subtitle_style not in SUBTITLE_STYLES:
        raise HTTPException(status_code=400, detail="Style de sous-titres invalide.")
    if quality not in ALLOWED_QUALITIES:
        raise HTTPException(status_code=400, detail="Qualité de rendu invalide.")


def _purge_uploads() -> None:
    now = time.time()
    expired = [
        upload_id
        for upload_id, session in _uploads.items()
        if now - session["updated"] > UPLOAD_IDLE_SECONDS
    ]
    for upload_id in expired:
        session = _uploads.pop(upload_id, None)
        if session:
            Path(session["path"]).unlink(missing_ok=True)


async def _start_job_from_file(
    temporary: Path,
    filename: str,
    mode: str,
    profile_id: str | None,
    count: int,
    subtitle_style: str,
    quality: str,
) -> dict:
    try:
        info = probe_video(temporary)
    except MediaError as error:
        raise HTTPException(
            status_code=400,
            detail=f"Fichier vidéo illisible : {error}",
        ) from error
    if info["duration"] < 5:
        raise HTTPException(
            status_code=400, detail="La vidéo est trop courte (5 secondes minimum)."
        )

    options = {
        "mode": mode,
        "profile_id": profile_id if mode == "face" else None,
        "count": count,
        "subtitle_style": subtitle_style,
        "quality": quality,
        "format": "9:16",
        "source_duration": round(info["duration"], 1),
        "source_width": info["width"],
        "source_height": info["height"],
        "source_size": info["size"],
    }
    job = job_service.create_and_submit(temporary, filename, options)
    return {"job": _job_payload(job)}


async def _save_upload(upload: UploadFile, destination: Path) -> int:
    size = 0
    with open(destination, "wb") as handle:
        while chunk := await upload.read(1024 * 1024):
            size += len(chunk)
            if size > MAX_UPLOAD_BYTES:
                handle.close()
                destination.unlink(missing_ok=True)
                raise HTTPException(
                    status_code=413,
                    detail=(
                        "Fichier trop volumineux. La limite est de "
                        f"{_upload_limit_label()}."
                    ),
                )
            handle.write(chunk)
    await upload.close()
    return size


@router.post("/api/jobs", status_code=202)
async def create_job(
    file: UploadFile = File(...),
    mode: str = Form("auto"),
    profile_id: str | None = Form(None),
    count: int = Form(5),
    subtitle_style: str = Form("bold"),
    quality: str = Form("standard"),
) -> dict:
    filename, suffix = _video_suffix(file.filename or "video.mp4")
    _validate_job_options(mode, profile_id, count, subtitle_style, quality)

    logger.info(
        "Job request: mode=%s count=%d subtitles=%s quality=%s",
        mode,
        count,
        subtitle_style,
        quality,
    )

    temporary = TMP_DIR / f"upload_{uuid.uuid4().hex}{suffix}"
    try:
        size = await _save_upload(file, temporary)
        if size == 0:
            raise HTTPException(status_code=400, detail="Le fichier importé est vide.")
        return await _start_job_from_file(
            temporary, filename, mode, profile_id, count, subtitle_style, quality
        )
    except HTTPException:
        temporary.unlink(missing_ok=True)
        raise
    except Exception as error:
        temporary.unlink(missing_ok=True)
        raise HTTPException(
            status_code=500, detail=f"Impossible de lancer la génération : {error}"
        ) from error


@router.post("/api/uploads", status_code=201)
def start_chunked_upload(payload: UploadStart) -> dict:
    _purge_uploads()
    filename, suffix = _video_suffix(payload.filename)
    if payload.size > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Fichier trop volumineux. La limite est de {_upload_limit_label()}.",
        )
    if len(_uploads) >= MAX_OPEN_UPLOADS:
        raise HTTPException(
            status_code=429,
            detail="Trop d'imports sont déjà en cours. Réessayez dans un instant.",
        )

    upload_id = uuid.uuid4().hex
    path = TMP_DIR / f"chunk_{upload_id}{suffix}"
    path.touch()
    _uploads[upload_id] = {
        "path": path,
        "filename": filename,
        "size": payload.size,
        "received": 0,
        "updated": time.time(),
        "lock": asyncio.Lock(),
    }
    logger.info("Chunked upload started: %s (%d bytes)", filename, payload.size)
    return {
        "upload_id": upload_id,
        "chunk_size": CHUNK_BYTES,
        "received": 0,
        "size": payload.size,
    }


@router.get("/api/uploads/{upload_id}")
def chunked_upload_status(upload_id: str) -> dict:
    _purge_uploads()
    session = _uploads.get(upload_id)
    if not session:
        raise HTTPException(status_code=404, detail="Import introuvable ou expiré.")
    return {
        "upload_id": upload_id,
        "chunk_size": CHUNK_BYTES,
        "received": session["received"],
        "size": session["size"],
    }


@router.put("/api/uploads/{upload_id}")
async def upload_chunk(
    upload_id: str,
    request: Request,
    offset: int = Query(..., ge=0),
) -> dict:
    _purge_uploads()
    session = _uploads.get(upload_id)
    if not session:
        raise HTTPException(status_code=404, detail="Import introuvable ou expiré.")

    async with session["lock"]:
        if offset != session["received"]:
            raise HTTPException(
                status_code=409,
                detail={
                    "message": "Le morceau ne correspond pas à la position attendue.",
                    "received": session["received"],
                },
            )
        remaining = session["size"] - session["received"]
        declared = request.headers.get("content-length")
        if declared is not None:
            try:
                length = int(declared)
            except ValueError as error:
                raise HTTPException(status_code=400, detail="Taille de morceau invalide.") from error
            if length <= 0 or length > CHUNK_BYTES or length > remaining:
                raise HTTPException(status_code=400, detail="Morceau trop volumineux.")

        written = 0
        try:
            with open(session["path"], "r+b") as handle:
                handle.seek(offset)
                async for chunk in request.stream():
                    if not chunk:
                        continue
                    if written + len(chunk) > remaining or written + len(chunk) > CHUNK_BYTES:
                        handle.seek(offset)
                        handle.truncate()
                        written = 0
                        raise HTTPException(status_code=400, detail="Morceau trop volumineux.")
                    handle.write(chunk)
                    written += len(chunk)
        finally:
            session["received"] = offset + written
            session["updated"] = time.time()

        if written == 0:
            raise HTTPException(status_code=400, detail="Morceau vide.")
        return {"received": session["received"], "size": session["size"]}


@router.post("/api/uploads/{upload_id}/complete", status_code=202)
async def complete_chunked_upload(
    upload_id: str,
    mode: str = Form("auto"),
    profile_id: str | None = Form(None),
    count: int = Form(5),
    subtitle_style: str = Form("bold"),
    quality: str = Form("standard"),
) -> dict:
    _purge_uploads()
    session = _uploads.get(upload_id)
    if not session:
        raise HTTPException(status_code=404, detail="Import introuvable ou expiré.")
    _validate_job_options(mode, profile_id, count, subtitle_style, quality)

    async with session["lock"]:
        if session["received"] != session["size"]:
            raise HTTPException(
                status_code=409,
                detail={
                    "message": "L'import n'est pas terminé.",
                    "received": session["received"],
                },
            )
        temporary = Path(session["path"])
        filename = session["filename"]
        _uploads.pop(upload_id, None)

    try:
        return await _start_job_from_file(
            temporary, filename, mode, profile_id, count, subtitle_style, quality
        )
    except HTTPException:
        temporary.unlink(missing_ok=True)
        raise
    except Exception as error:
        temporary.unlink(missing_ok=True)
        raise HTTPException(
            status_code=500, detail=f"Impossible de lancer la génération : {error}"
        ) from error


@router.get("/api/jobs")
def list_jobs(limit: int = Query(15, ge=1, le=50)) -> dict:
    jobs = [_job_payload(job) for job in job_service.list_job_records(limit)]
    return {"jobs": jobs, "count": len(jobs)}


@router.get("/api/jobs/{job_id}")
def get_job(job_id: str) -> dict:
    job = job_service.get_job_record(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Génération introuvable.")
    return {"job": _job_payload(job)}


@router.get("/api/jobs/{job_id}/download")
def download_job(job_id: str):
    job = job_service.get_job_record(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Génération introuvable.")
    try:
        archive = job_service.download_job_archive(job_id)
    except job_service.JobError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return FileResponse(
        archive,
        media_type="application/zip",
        filename=f"shortmaker_{job_id[:8]}.zip",
    )


@router.get("/api/clips/{job_id}/{clip_index}/download")
def download_clip(job_id: str, clip_index: int):
    job = job_service.get_job_record(job_id)
    if not job or not job.get("result"):
        raise HTTPException(status_code=404, detail="Short introuvable.")
    clips = job["result"].get("shorts", [])
    if not 1 <= clip_index <= len(clips):
        raise HTTPException(status_code=404, detail="Short introuvable.")
    clip = clips[clip_index - 1]
    folder = job.get("output_dir")
    if not folder:
        raise HTTPException(status_code=404, detail="Fichier introuvable.")
    filename = Path(clip["file"]).name
    path = (Path(folder) / filename).resolve()
    if not str(path).startswith(str(Path(folder).resolve())) or not path.is_file():
        raise HTTPException(status_code=404, detail="Fichier introuvable.")
    return FileResponse(
        path,
        media_type="video/mp4",
        filename=filename,
    )


@router.websocket("/api/ws/jobs/{job_id}")
async def job_progress_socket(websocket: WebSocket, job_id: str) -> None:
    await websocket.accept()
    try:
        while True:
            job = job_service.get_job_record(job_id)
            if not job:
                await websocket.send_json({"error": "Génération introuvable."})
                break
            await websocket.send_json({"job": _job_payload(job)})
            if job["status"] in TERMINAL_STATUSES:
                break
            await asyncio.sleep(0.6)
    except WebSocketDisconnect:
        return
    except Exception:
        return
    finally:
        try:
            await websocket.close()
        except Exception:
            pass

