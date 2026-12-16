"""Background job orchestration for the Target Speaker Focus pipeline."""

from __future__ import annotations

import os
import re
import shutil
import tempfile
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

from ..config import (
    OUTPUT_DIR,
    TMP_DIR,
    UPLOAD_DIR,
)
from .. import db
from . import analysis, diarization, render, selection, tracking, transcription
from .face_engine import engine
from .media import (
    MediaError,
    extract_audio,
    extract_wav,
    make_poster,
    probe_video,
    zip_folder,
)

STAGES = [
    {"id": "prepare", "label": "Préparation du fichier", "weight": 0.03},
    {"id": "audio", "label": "Extraction audio", "weight": 0.07},
    {"id": "transcription", "label": "Transcription et diarisation", "weight": 0.22},
    {"id": "analysis", "label": "Analyse intelligente", "weight": 0.13},
    {"id": "faces", "label": "Détection du visage ciblé", "weight": 0.20},
    {"id": "selection", "label": "Sélection des moments", "weight": 0.05},
    {"id": "render", "label": "Génération et rendu vidéo", "weight": 0.28},
    {"id": "finalize", "label": "Finalisation", "weight": 0.02},
]
STAGE_ORDER = [stage["id"] for stage in STAGES]
STAGE_WEIGHTS = {stage["id"]: stage["weight"] for stage in STAGES}


class JobError(RuntimeError):
    pass


_executor = ThreadPoolExecutor(
    max_workers=max(1, int(os.getenv("SHORTMAKER_JOB_WORKERS", "2"))),
    thread_name_prefix="shortmaker-job",
)
_state_lock = threading.Lock()
_jobs: dict[str, dict[str, Any]] = {}


def safe_folder_name(filename: str) -> str:
    name = os.path.splitext(os.path.basename(filename))[0]
    safe = re.sub(r"[^A-Za-z0-9À-ÿ _-]", "", name).strip()
    return (safe.replace(" ", "_") or "video")[:60]


def _overall_progress(stage_id: str, ratio: float) -> float:
    completed = 0.0
    for stage in STAGES:
        if stage["id"] == stage_id:
            completed += stage["weight"] * max(0.0, min(1.0, ratio))
            break
        completed += stage["weight"]
    return round(min(100.0, completed * 100), 1)


def _now() -> str:
    return db.now_iso()


def create_job_record(
    filename: str,
    mode: str,
    options: dict[str, Any],
    output_dir: str | None = None,
) -> dict[str, Any]:
    job_id = uuid.uuid4().hex
    timestamp = _now()
    job = {
        "id": job_id,
        "filename": filename,
        "status": "queued",
        "stage": "queued",
        "progress": 0.0,
        "message": "En attente de traitement",
        "mode": mode,
        "options": dict(options),
        "result": None,
        "error": None,
        "output_dir": output_dir,
        "created_at": timestamp,
        "updated_at": timestamp,
    }
    with _state_lock:
        _jobs[job_id] = dict(job)
    return dict(job)


def update_job_record(job_id: str, **fields: Any) -> None:
    if not fields:
        return
    with _state_lock:
        job = _jobs.get(job_id)
        if not job:
            return
        job.update(fields)
        job["updated_at"] = _now()


def get_job_record(job_id: str) -> dict[str, Any] | None:
    with _state_lock:
        job = _jobs.get(job_id)
        return dict(job) if job else None


def list_job_records(limit: int = 25) -> list[dict[str, Any]]:
    limit = max(1, min(limit, 100))
    with _state_lock:
        jobs = sorted(_jobs.values(), key=lambda item: item["created_at"], reverse=True)
        return [dict(job) for job in jobs[:limit]]


def _set_progress(
    job_id: str,
    stage_id: str,
    ratio: float,
    message: str,
    status: str = "processing",
) -> None:
    progress = 100.0 if status == "completed" else _overall_progress(stage_id, ratio)
    update_job_record(
        job_id,
        status=status,
        stage=stage_id,
        progress=progress,
        message=message,
    )


def stages_for(job: dict[str, Any]) -> list[dict[str, Any]]:
    status = job["status"]
    current = job["stage"]
    current_index = STAGE_ORDER.index(current) if current in STAGE_ORDER else len(STAGES)
    result = []
    for index, stage in enumerate(STAGES):
        if status == "failed" and index == current_index:
            state = "error"
        elif status == "completed" or index < current_index:
            state = "done"
        elif index == current_index:
            state = "active"
        else:
            state = "pending"
        result.append({**stage, "status": state, "weight": stage["weight"]})
    return result


def _profile_embedding(profile_id: str) -> tuple[dict[str, Any], np.ndarray]:
    profile = db.get_profile(profile_id)
    if not profile:
        raise JobError("Le profil de visage sélectionné est introuvable.")
    try:
        reference = engine.average_embedding(profile["embeddings"])
    except Exception as error:
        raise JobError(f"Profil de visage inutilisable : {error}") from error
    return profile, reference


def _render_folder(job_id: str, filename: str) -> tuple[str, Path]:
    folder_name = f"{safe_folder_name(filename)}_{job_id[:8]}"
    folder = OUTPUT_DIR / folder_name
    folder.mkdir(parents=True, exist_ok=True)
    return folder_name, folder


def create_and_submit(
    upload_path: str | Path,
    original_filename: str,
    options: dict[str, Any],
) -> dict[str, Any]:
    upload_path = Path(upload_path)
    job = create_job_record(original_filename, options.get("mode", "auto"), options)
    job_id = job["id"]
    target = UPLOAD_DIR / f"{job_id}.mp4"
    shutil.move(str(upload_path), target)
    _executor.submit(_run_job, job_id, target, original_filename, options)
    return get_job_record(job_id)  # type: ignore[return-value]

def _run_job(
    job_id: str,
    video_path: Path,
    original_filename: str,
    options: dict[str, Any],
) -> None:
    work_dir = TMP_DIR / job_id
    audio_path = work_dir / "audio.mp3"
    wav_path = work_dir / "audio.wav"
    try:
        work_dir.mkdir(parents=True, exist_ok=True)
        _set_progress(job_id, "prepare", 0.2, "Analyse du fichier vidéo…")

        info = probe_video(video_path)
        if not info["has_audio"]:
            raise JobError("Cette vidéo ne contient aucune piste audio.")

        mode = options.get("mode", "auto")
        count = int(options.get("count", 5))
        subtitle_style = options.get("subtitle_style", "bold")
        quality = options.get("quality", "standard")
        profile = None
        reference = None
        if mode == "face":
            profile_id = options.get("profile_id")
            if not profile_id:
                raise JobError("Sélectionnez un profil de visage pour le mode ciblé.")
            profile, reference = _profile_embedding(profile_id)

        _set_progress(job_id, "prepare", 1.0, "Fichier validé")

        _set_progress(job_id, "audio", 0.05, "Extraction de la piste audio…")
        extract_audio(video_path, audio_path)
        extract_wav(audio_path, wav_path)
        _set_progress(job_id, "audio", 1.0, "Audio extrait")

        _set_progress(job_id, "transcription", 0.02, "Transcription Whisper en cours…")
        segments = transcription.transcribe(audio_path, work_dir)
        if not segments:
            raise JobError("Aucune parole n'a été détectée dans cette vidéo.")
        _set_progress(
            job_id,
            "transcription",
            0.7,
            f"{len(segments)} segments transcrits, identification des intervenants…",
        )
        segments = diarization.diarize(wav_path, audio_path, segments)
        speakers = diarization.speaker_stats(segments)
        _set_progress(
            job_id,
            "transcription",
            1.0,
            f"{len(speakers)} intervenant(s) identifié(s)",
        )

        _set_progress(job_id, "analysis", 0.1, "Analyse sémantique des meilleurs moments…")
        candidates = analysis.analyze_transcription(segments, info["duration"])
        _set_progress(
            job_id,
            "analysis",
            1.0,
            f"{len(candidates)} moments forts détectés par l'IA",
        )

        _set_progress(
            job_id,
            "faces",
            0.01,
            "Analyse des visages en cours…",
        )

        def face_progress(ratio: float) -> None:
            message = (
                "Suivi du visage ciblé en cours…"
                if mode == "face"
                else "Analyse des visages en cours…"
            )
            _set_progress(job_id, "faces", 0.01 + 0.99 * ratio, message)

        samples = tracking.track_video(
            video_path,
            duration=info["duration"],
            reference=reference,
            tmp_dir=work_dir,
            progress=face_progress,
            keyframes=True,
        )
        # Keyframe sampling keeps long videos fast; gaps between keyframes are
        # bridged because the fine pass before rendering re-tracks each clip.
        dense_track = tracking.build_dense_track(
            samples, info["duration"], max_gap=12.0
        )
        dense_track = tracking.smooth_track(
            dense_track, info["width"], info["height"]
        )
        target_speaker = None
        affinity: dict[str, float] = {}
        if mode == "face":
            target_speaker, affinity = selection.pick_target_speaker(segments, dense_track)
            if target_speaker is None:
                raise JobError(
                    "Impossible d'associer le visage ciblé à une voix. Essayez avec "
                    "des photos plus nettes ou une vidéo où le visage est visible."
                )
            _set_progress(
                job_id,
                "faces",
                1.0,
                f"Visage et voix associés ({target_speaker})",
            )
        else:
            _set_progress(job_id, "faces", 1.0, "Analyse des visages terminée")

        _set_progress(job_id, "selection", 0.2, "Sélection des meilleurs passages…")
        highlights = selection.select_highlights(
            candidates,
            segments,
            dense_track,
            mode,
            target_speaker,
            count,
            info["duration"],
        )
        if not highlights:
            raise JobError(
                "Aucun passage exploitable n'a pu être sélectionné. Essayez une "
                "vidéo plus longue ou un autre profil de visage."
            )
        _set_progress(
            job_id,
            "selection",
            1.0,
            f"{len(highlights)} passages sélectionnés",
        )

        folder_name, folder = _render_folder(job_id, original_filename)
        clips: list[dict[str, Any]] = []
        render_errors: list[str] = []
        total = len(highlights)
        for index, highlight in enumerate(highlights):
            clip_start = float(highlight["start"])
            clip_end = float(highlight["end"])
            base = f"short_{index + 1:02d}"
            title_slug = re.sub(r"[^A-Za-z0-9À-ÿ]+", "_", highlight["title"]).strip("_")[:50]
            filename = f"{base}_{title_slug or 'moment'}.mp4"
            output_path = folder / filename
            clip_track = tracking.clip_track(dense_track, clip_start, clip_end)

            _set_progress(
                job_id,
                "render",
                (index + 0.15) / max(1, total),
                f"Optimisation du cadrage du Short {index + 1}/{total}…",
            )
            try:
                fine_samples = tracking.track_window(
                    video_path, clip_start, clip_end, reference, sample_fps=2.0
                )
                fine_track = tracking.build_dense_track(
                    fine_samples, clip_end - clip_start, interval=0.5, max_gap=2.5
                )
                if any(point.get("cx") is not None for point in fine_track):
                    clip_track = tracking.smooth_track(
                        fine_track, info["width"], info["height"]
                    )
            except tracking.TrackingError:
                # Keep the coarse track when the refinement cannot run.
                pass

            def clip_progress(ratio: float, index: int = index) -> None:
                _set_progress(
                    job_id,
                    "render",
                    (index + 0.15 + 0.85 * ratio) / max(1, total),
                    f"Rendu du Short {index + 1}/{total}…",
                )

            _set_progress(
                job_id,
                "render",
                (index + 0.15) / max(1, total),
                f"Rendu du Short {index + 1}/{total}…",
            )
            try:
                render_info = render.render_clip(
                    video_path,
                    output_path,
                    clip_start,
                    clip_end,
                    clip_track,
                    segments,
                    subtitle_style,
                    quality,
                    progress=clip_progress,
                )
            except render.RenderError as error:
                # One broken passage must not discard the other Shorts.
                render_errors.append(str(error))
                continue

            poster_name = f"{base}_{title_slug or 'moment'}.jpg"
            poster_path = folder / poster_name
            try:
                make_poster(output_path, poster_path)
            except MediaError:
                poster_name = ""

            clips.append(
                {
                    # Download indexing follows the rendered list, which may be
                    # shorter than the highlight list when a clip fails.
                    "id": f"{job_id}-{len(clips) + 1}",
                    "title": highlight["title"],
                    "file": f"/generated-shorts/{folder_name}/{filename}",
                    "download": f"/api/clips/{job_id}/{len(clips) + 1}/download",
                    "poster": (
                        f"/generated-shorts/{folder_name}/{poster_name}"
                        if poster_name
                        else ""
                    ),
                    "duration": round(clip_end - clip_start, 1),
                    "score": highlight.get("score", 5),
                    "start": clip_start,
                    "end": clip_end,
                    "face_ratio": highlight.get("face_ratio", 0),
                    "speech_ratio": highlight.get("speech_ratio", 0),
                    "width": render_info["width"],
                    "height": render_info["height"],
                    "stage": "done",
                }
            )

        if not clips:
            detail = render_errors[0] if render_errors else "erreur de rendu inconnue"
            raise JobError(f"Aucun Short n'a pu être rendu. {detail}")

        _set_progress(job_id, "finalize", 0.5, "Nettoyage des fichiers temporaires…")
        result = {
            "job_id": job_id,
            "mode": mode,
            "video_folder_name": folder_name,
            "total_shorts_generated": len(clips),
            "shorts": clips,
            "render_warnings": render_errors,
            "video": {
                "duration": round(info["duration"], 1),
                "width": info["width"],
                "height": info["height"],
                "fps": info["fps"],
                "size": info["size"],
            },
            "speakers": speakers,
            "target_speaker": target_speaker,
            "speaker_affinity": {key: round(value, 3) for key, value in affinity.items()},
            "profile": {"id": profile["id"], "name": profile["name"]} if profile else None,
            "download_url": f"/api/jobs/{job_id}/download",
        }
        update_job_record(job_id, result=result, output_dir=str(folder))
        if render_errors:
            message = f"{len(clips)} Shorts générés ({len(render_errors)} en échec)"
        else:
            message = "Shorts générés avec succès"
        _set_progress(job_id, "finalize", 1.0, message, status="completed")
    except (JobError, MediaError, transcription.TranscriptionError,
            analysis.AnalysisError, tracking.TrackingError, render.RenderError,
            diarization.DiarizationError) as error:
        update_job_record(
            job_id,
            status="failed",
            stage="error",
            error=str(error),
            message=str(error),
        )
    except Exception as error:  # pragma: no cover - defensive
        update_job_record(
            job_id,
            status="failed",
            stage="error",
            error=f"Erreur interne : {error}",
            message=f"Erreur interne : {error}",
        )
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        video_path.unlink(missing_ok=True)


def download_job_archive(job_id: str) -> Path:
    job = get_job_record(job_id)
    if not job or job["status"] != "completed" or not job["output_dir"]:
        raise JobError("Aucun résultat à télécharger pour cette génération.")
    folder = Path(job["output_dir"])
    if not folder.is_dir():
        raise JobError("Dossier de sortie introuvable.")
    archive = folder / f"shorts_{job_id[:8]}.zip"
    if not archive.exists():
        zip_folder(folder, archive)
    return archive


def run_legacy(
    video_path: str | Path,
    original_filename: str,
    output_root: Path | None = None,
) -> dict[str, Any]:
    """Synchronous pipeline kept for the original /process-podcast endpoint."""
    video_path = Path(video_path)
    original_filename = Path(original_filename).name
    info = probe_video(video_path)
    if not info["has_audio"]:
        raise JobError("Cette vidéo ne contient aucune piste audio.")

    work_dir = Path(tempfile.mkdtemp(prefix="shortmaker_legacy_", dir=str(TMP_DIR)))
    audio_path = work_dir / "audio.mp3"
    try:
        extract_audio(video_path, audio_path)
        wav_path = work_dir / "audio.wav"
        extract_wav(audio_path, wav_path)
        segments = transcription.transcribe(audio_path, work_dir)
        if not segments:
            raise JobError("Aucune parole détectée.")
        segments = diarization.diarize(wav_path, audio_path, segments)
        candidates = analysis.analyze_transcription(segments, info["duration"])
        highlights = selection.select_highlights(
            candidates, segments, [], "auto", None, 10, info["duration"]
        )
        folder_name = safe_folder_name(original_filename)
        folder = (output_root or OUTPUT_DIR) / folder_name
        folder.mkdir(parents=True, exist_ok=True)
        shorts: list[dict[str, Any]] = []
        for index, highlight in enumerate(highlights):
            filename = os.path.basename(
                f"short_{index + 1}_{re.sub(r'[^A-Za-z0-9À-ÿ_-]+', '_', highlight['title'])[:50]}.mp4"
            )
            output_path = folder / filename
            render.render_clip(
                video_path,
                output_path,
                highlight["start"],
                highlight["end"],
                [],
                [],
                "none",
                "standard",
            )
            shorts.append(
                {
                    "titre": highlight["title"],
                    "fichier": f"/generated-shorts/{folder_name}/{filename}",
                    "score": highlight["score"],
                }
            )
        return {
            "status": "success",
            "total_shorts_generated": len(shorts),
            "shorts": shorts,
            "video_folder_name": folder_name,
            "download_url": f"/download-shorts/{folder_name}",
        }
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
