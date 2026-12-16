"""Generation jobs API: upload, progress, results and downloads.

Jobs are stored in memory only (no database persistence).
"""

from __future__ import annotations

import asyncio
import logging
import os
import shutil
import uuid
from pathlib import Path

from fastapi import (
    APIRouter,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import FileResponse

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
                        f"{MAX_UPLOAD_BYTES // (1024 * 1024)} Mo."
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
    filename = Path(file.filename or "video.mp4").name
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Format non supporté. Importez un fichier MP4, MOV, MKV ou WebM.",
        )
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

