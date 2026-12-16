"""Face profile API: create, list, delete reusable Target Speaker profiles."""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from .. import db
from ..config import (
    MAX_PHOTO_BYTES,
    MAX_PROFILE_PHOTOS,
    MIN_PROFILE_PHOTOS,
    PROFILE_DIR,
)
from ..services.face_engine import FaceEngineError, engine

router = APIRouter(prefix="/api/faces", tags=["faces"])

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/bmp"}


def _public_profile(profile: dict) -> dict:
    return {
        "id": profile["id"],
        "name": profile["name"],
        "created_at": profile["created_at"],
        "photos_count": len(profile.get("photos", [])),
        "thumbnail": (
            f"/api/faces/profiles/{profile['id']}/thumbnail"
            if profile.get("thumbnail")
            else None
        ),
    }


@router.get("/profiles")
def list_profiles() -> dict:
    profiles = [_public_profile(profile) for profile in db.list_profiles()]
    return {"profiles": profiles, "count": len(profiles)}


@router.post("/profiles", status_code=201)
async def create_profile(
    name: str = Form(...),
    photos: list[UploadFile] = File(...),
) -> dict:
    clean_name = " ".join(name.split()).strip()
    if not clean_name:
        raise HTTPException(status_code=400, detail="Donnez un nom au profil.")
    if len(clean_name) > 60:
        raise HTTPException(status_code=400, detail="Le nom du profil est trop long (60 caractères maximum).")
    if not MIN_PROFILE_PHOTOS <= len(photos) <= MAX_PROFILE_PHOTOS:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Ajoutez entre {MIN_PROFILE_PHOTOS} et {MAX_PROFILE_PHOTOS} photos "
                "de référence."
            ),
        )

    try:
        engine.ensure_ready()
    except FaceEngineError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error

    profile_dir = PROFILE_DIR / uuid.uuid4().hex
    profile_dir.mkdir(parents=True, exist_ok=True)

    embeddings: list[list[float]] = []
    saved_photos: list[str] = []
    results: list[dict] = []
    thumbnail_bytes: bytes | None = None

    try:
        for index, photo in enumerate(photos):
            suffix = Path(photo.filename or "photo.jpg").suffix.lower() or ".jpg"
            if suffix not in {".jpg", ".jpeg", ".png", ".webp", ".bmp"}:
                results.append(
                    {"index": index, "ok": False, "error": "Format d'image non supporté."}
                )
                continue
            if photo.content_type and photo.content_type not in ALLOWED_IMAGE_TYPES:
                results.append(
                    {"index": index, "ok": False, "error": "Format d'image non supporté."}
                )
                continue

            target = profile_dir / f"photo_{index + 1}{suffix}"
            size = 0
            with open(target, "wb") as handle:
                while chunk := await photo.read(1024 * 1024):
                    size += len(chunk)
                    if size > MAX_PHOTO_BYTES:
                        raise HTTPException(
                            status_code=413,
                            detail=f"La photo {index + 1} dépasse la taille maximale autorisée.",
                        )
                    handle.write(chunk)
            await photo.close()

            if size == 0:
                target.unlink(missing_ok=True)
                results.append(
                    {"index": index, "ok": False, "error": "Fichier image vide."}
                )
                continue

            analysis = engine.analyse_reference(target)
            if not analysis.get("ok"):
                target.unlink(missing_ok=True)
                results.append(
                    {
                        "index": index,
                        "ok": False,
                        "error": analysis.get("error", "Visage inexploitable."),
                    }
                )
                continue

            embeddings.append(analysis["embedding"])
            saved_photos.append(target.name)
            if thumbnail_bytes is None:
                thumbnail_bytes = analysis["thumbnail"]
            results.append(
                {
                    "index": index,
                    "ok": True,
                    "face": analysis.get("face"),
                    "blur": analysis.get("blur"),
                    "extra_faces": analysis.get("extra_faces", 0),
                }
            )

        if len(embeddings) < MIN_PROFILE_PHOTOS:
            raise HTTPException(
                status_code=400,
                detail={
                    "message": (
                        "Au moins "
                        f"{MIN_PROFILE_PHOTOS} photos exploitables sont nécessaires. "
                        "Vérifiez la netteté, la luminosité et la taille du visage."
                    ),
                    "images": results,
                },
            )

        thumbnail_name = None
        if thumbnail_bytes:
            thumbnail_path = profile_dir / "thumbnail.jpg"
            thumbnail_path.write_bytes(thumbnail_bytes)
            thumbnail_name = str(thumbnail_path.relative_to(PROFILE_DIR))

        profile = db.create_profile(
            clean_name,
            embeddings,
            [str((profile_dir / name_).relative_to(PROFILE_DIR)) for name_ in saved_photos],
            thumbnail_name,
        )
        return {
            "profile": _public_profile(profile),
            "images": results,
        }
    except HTTPException:
        shutil.rmtree(profile_dir, ignore_errors=True)
        raise
    except Exception as error:
        shutil.rmtree(profile_dir, ignore_errors=True)
        raise HTTPException(status_code=500, detail=f"Création du profil impossible : {error}") from error


@router.delete("/profiles/{profile_id}")
def delete_profile(profile_id: str) -> dict:
    profile = db.get_profile(profile_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Profil introuvable.")
    if profile.get("photos"):
        folder = (PROFILE_DIR / profile["photos"][0]).resolve().parent
        profile_root = PROFILE_DIR.resolve()
        if str(folder).startswith(str(profile_root)):
            shutil.rmtree(folder, ignore_errors=True)
    db.delete_profile(profile_id)
    return {"deleted": True, "id": profile_id}


@router.get("/profiles/{profile_id}/thumbnail")
def profile_thumbnail(profile_id: str) -> FileResponse:
    profile = db.get_profile(profile_id)
    if not profile or not profile.get("thumbnail"):
        raise HTTPException(status_code=404, detail="Miniature introuvable.")
    path = (PROFILE_DIR / profile["thumbnail"]).resolve()
    if not str(path).startswith(str(PROFILE_DIR.resolve())) or not path.is_file():
        raise HTTPException(status_code=404, detail="Miniature introuvable.")
    return FileResponse(path, media_type="image/jpeg")
