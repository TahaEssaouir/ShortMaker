"""FFmpeg / FFprobe helpers shared by the tracking and rendering services."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import zipfile
from pathlib import Path
from typing import Callable, Iterable

FFMPEG = os.getenv("FFMPEG_BINARY", "ffmpeg")
FFPROBE = os.getenv("FFPROBE_BINARY", "ffprobe")

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
ProgressCallback = Callable[[float], None] | None


class MediaError(RuntimeError):
    pass


def _popen_kwargs() -> dict:
    if os.name == "nt":
        return {"creationflags": CREATE_NO_WINDOW}
    return {}


def _decode_error(stderr: bytes | str | None) -> str:
    if not stderr:
        return "Erreur FFmpeg inconnue."
    text = stderr.decode("utf-8", errors="replace") if isinstance(stderr, bytes) else stderr
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[-1] if lines else "Erreur FFmpeg inconnue."


def ffprobe(path: str | Path) -> dict:
    command = [
        FFPROBE,
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    try:
        completed = subprocess.run(
            command, capture_output=True, timeout=120, **_popen_kwargs()
        )
    except FileNotFoundError as error:
        raise MediaError("FFprobe est introuvable. Installez FFmpeg.") from error
    if completed.returncode != 0:
        raise MediaError(_decode_error(completed.stderr))
    try:
        return json.loads(completed.stdout.decode("utf-8", errors="replace"))
    except json.JSONDecodeError as error:
        raise MediaError("Réponse FFprobe illisible.") from error


def probe_video(path: str | Path) -> dict:
    data = ffprobe(path)
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if video is None:
        raise MediaError("Aucun flux vidéo détecté dans ce fichier.")

    duration = 0.0
    format_info = data.get("format", {})
    try:
        duration = float(format_info.get("duration") or video.get("duration") or 0)
    except (TypeError, ValueError):
        duration = 0.0
    if duration <= 0:
        raise MediaError("Durée de la vidéo invalide.")

    frame_rate = 30.0
    for key in ("avg_frame_rate", "r_frame_rate"):
        value = video.get(key)
        if value and value not in ("0/0", "0"):
            try:
                numerator, denominator = value.split("/")
                if float(denominator) > 0:
                    frame_rate = float(numerator) / float(denominator)
                    break
            except (ValueError, ZeroDivisionError):
                continue

    size = 0
    try:
        size = int(format_info.get("size") or os.path.getsize(path))
    except (TypeError, ValueError, OSError):
        size = 0

    return {
        "duration": duration,
        "width": int(video.get("width") or 0),
        "height": int(video.get("height") or 0),
        "fps": round(frame_rate, 3),
        "has_audio": audio is not None,
        "video_codec": video.get("codec_name"),
        "audio_codec": audio.get("codec_name") if audio else None,
        "size": size,
        "format": format_info.get("format_name"),
    }


def probe_duration(path: str | Path) -> float:
    """Duration in seconds for any media file (audio or video)."""
    data = ffprobe(path)
    format_info = data.get("format", {})
    try:
        duration = float(format_info.get("duration") or 0)
    except (TypeError, ValueError):
        duration = 0.0
    if duration > 0:
        return duration
    for stream in data.get("streams", []):
        try:
            duration = max(duration, float(stream.get("duration") or 0))
        except (TypeError, ValueError):
            continue
    if duration <= 0:
        raise MediaError("Durée du média invalide.")
    return duration


def run_ffmpeg(
    arguments: Iterable[str],
    duration: float | None = None,
    progress: ProgressCallback = None,
    timeout: int | None = None,
) -> None:
    command = [FFMPEG, "-hide_banner", "-nostdin", "-y"]
    if progress is not None:
        command.extend(["-nostats", "-progress", "pipe:1"])
    command.extend(arguments)

    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE if progress else subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        **_popen_kwargs(),
    )
    stderr_buffer = b""
    try:
        if progress and process.stdout is not None:
            for raw_line in process.stdout:
                line = raw_line.decode("utf-8", errors="replace").strip()
                if line.startswith(("out_time_us=", "out_time_ms=")) and duration:
                    try:
                        microseconds = float(line.split("=", 1)[1])
                        ratio = min(1.0, max(0.0, microseconds / 1_000_000 / duration))
                        progress(ratio)
                    except ValueError:
                        continue
                elif line == "progress=end":
                    progress(1.0)
            process.stdout.close()
        stderr_buffer = process.stderr.read() if process.stderr else b""
        return_code = process.wait(timeout=timeout)
    except Exception:
        process.kill()
        raise
    if return_code != 0:
        raise MediaError(_decode_error(stderr_buffer))


def extract_audio(video_path: str | Path, audio_path: str | Path) -> None:
    run_ffmpeg(
        [
            "-i",
            str(video_path),
            "-vn",
            "-acodec",
            "libmp3lame",
            "-ab",
            "32k",
            "-ac",
            "1",
            "-ar",
            "16000",
            str(audio_path),
        ],
        timeout=3600,
    )


def extract_wav(video_path: str | Path, wav_path: str | Path) -> None:
    """Mono 16 kHz PCM used by the lightweight diarization."""
    run_ffmpeg(
        [
            "-i",
            str(video_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "pcm_s16le",
            str(wav_path),
        ],
        timeout=3600,
    )


def extract_frames(
    video_path: str | Path,
    frames_dir: str | Path,
    sample_fps: float,
    max_width: int = 960,
    progress: ProgressCallback = None,
) -> list[Path]:
    frames_dir = Path(frames_dir)
    frames_dir.mkdir(parents=True, exist_ok=True)
    for stale in frames_dir.glob("frame_*.jpg"):
        stale.unlink(missing_ok=True)

    info = probe_video(video_path)
    duration = info["duration"]
    scale = f"scale='min({max_width},iw)':-2"
    run_ffmpeg(
        [
            "-i",
            str(video_path),
            "-an",
            "-vf",
            f"fps={sample_fps},{scale}",
            "-q:v",
            "3",
            str(frames_dir / "frame_%06d.jpg"),
        ],
        duration=duration,
        progress=progress,
        timeout=3600,
    )
    return sorted(frames_dir.glob("frame_*.jpg"))


def make_thumbnail(
    video_path: str | Path,
    output_path: str | Path,
    at_second: float = 0.4,
    width: int = 480,
) -> None:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(
        [
            "-ss",
            f"{max(0.0, at_second):.3f}",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            "-vf",
            f"scale={width}:-2",
            "-q:v",
            "3",
            str(output_path),
        ],
        timeout=120,
    )


def make_poster(
    video_path: str | Path,
    output_path: str | Path,
    at_second: float = 0.2,
    width: int = 360,
    height: int = 640,
) -> None:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(
        [
            "-ss",
            f"{max(0.0, at_second):.3f}",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            "-vf",
            f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height}",
            "-q:v",
            "4",
            str(output_path),
        ],
        timeout=120,
    )


def zip_folder(folder: str | Path, archive: str | Path) -> Path:
    folder = Path(folder)
    archive = Path(archive)
    archive.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as handle:
        for path in sorted(folder.glob("*.mp4")):
            handle.write(path, arcname=path.name)
    return archive


def remove_tree(path: str | Path) -> None:
    shutil.rmtree(path, ignore_errors=True)
