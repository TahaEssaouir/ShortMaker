"""ShortMaker IA backend entry point.

The historical endpoints (/process-podcast, /generated-shorts,
/download-shorts) are kept for compatibility while the new studio API lives
under /api.
"""

from __future__ import annotations

import os
import re
import shutil
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from app import db
from app.compressor import compressor_lifespan
from app.compressor import router as compressor_router
from app.config import ALLOWED_ORIGINS, MAX_UPLOAD_BYTES, OUTPUT_DIR, TMP_DIR
from app.routers import faces, jobs, system
from app.services import jobs as job_service
from app.services.media import MediaError, probe_video, zip_folder


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init_db()
    async with compressor_lifespan():
        yield


db.init_db()

app = FastAPI(
    title="ShortMaker IA",
    version="2.0.0",
    description="Studio IA de création de Shorts avec Target Speaker Focus.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)

app.include_router(system.router)
app.include_router(faces.router)
app.include_router(jobs.router)
app.include_router(compressor_router)

app.mount(
    "/generated-shorts",
    StaticFiles(directory=str(OUTPUT_DIR)),
    name="generated-shorts",
)


@app.get("/")
def root() -> dict:
    return {
        "name": "ShortMaker IA",
        "version": "2.0.0",
        "status": "online",
        "docs": "/docs",
    }


# --- Legacy API --------------------------------------------------------------


@app.post("/process-podcast/")
async def process_podcast(file: UploadFile = File(...)) -> dict:
    filename = Path(file.filename or "video.mp4").name
    suffix = Path(filename).suffix.lower()
    if suffix not in {".mp4", ".mov", ".m4v", ".mkv", ".webm"}:
        raise HTTPException(status_code=400, detail="Format vidéo non supporté.")

    temporary = TMP_DIR / f"legacy_{uuid.uuid4().hex}{suffix}"
    size = 0
    try:
        with open(temporary, "wb") as handle:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    megabytes = MAX_UPLOAD_BYTES // (1024 * 1024)
                    label = (
                        f"{megabytes // 1024} Go"
                        if megabytes >= 1024 and megabytes % 1024 == 0
                        else f"{megabytes} Mo"
                    )
                    raise HTTPException(
                        status_code=413,
                        detail=f"Fichier trop volumineux. La limite est de {label}.",
                    )
                handle.write(chunk)
        await file.close()
        if size == 0:
            raise HTTPException(status_code=400, detail="Fichier vide.")
        try:
            probe_video(temporary)
        except MediaError as error:
            raise HTTPException(status_code=400, detail=f"Vidéo illisible : {error}") from error

        try:
            result = await run_in_threadpool(job_service.run_legacy, temporary, filename)
        except job_service.JobError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return result
    finally:
        temporary.unlink(missing_ok=True)


@app.get("/download-shorts/{folder_name}")
def download_shorts(folder_name: str):
    safe = re.sub(r"[^A-Za-z0-9À-ÿ _-]", "", folder_name).strip()
    if not safe or safe != folder_name:
        raise HTTPException(status_code=400, detail="Dossier invalide.")
    folder = (OUTPUT_DIR / safe).resolve()
    if not str(folder).startswith(str(OUTPUT_DIR.resolve())) or not folder.is_dir():
        raise HTTPException(status_code=404, detail="Dossier introuvable.")
    archive = OUTPUT_DIR / f"{safe}.zip"
    if not archive.exists():
        zip_folder(folder, archive)
    return FileResponse(
        archive,
        media_type="application/zip",
        filename=f"{safe}.zip",
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host=os.getenv("SHORTMAKER_HOST", "0.0.0.0"),
        port=int(os.getenv("SHORTMAKER_PORT", "8000")),
        reload=os.getenv("SHORTMAKER_RELOAD", "0") == "1",
    )
