"""FFmpeg rendering: dynamic 9:16 crop + burned-in subtitles."""

from __future__ import annotations

import math
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Callable

from ..config import QUALITY_PRESETS
from .media import MediaError, probe_video

ProgressCallback = Callable[[float], None] | None


class RenderError(RuntimeError):
    pass


# --- Subtitles ---------------------------------------------------------------

ASS_HEADER = """[Script Info]
ScriptType: v4.00+
WrapStyle: 0
ScaledBorderAndShadow: yes
PlayResX: {width}
PlayResY: {height}
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: ShortMaker,{font},{font_size},{primary},{secondary},{outline},{back},-1,0,0,0,100,100,0,0,1,{outline_size},{shadow},2,{margin_lr},{margin_lr},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

STYLES = {
    "bold": {
        "font": "Arial",
        "size": 0.058,
        "primary": "&H00FFFFFF",
        "secondary": "&H00FFFFFF",
        "outline_colour": "&H00000000",
        "back": "&H96000000",
        "outline": 3.4,
        "shadow": 1.4,
        "tag": "",
    },
    "minimal": {
        "font": "Arial",
        "size": 0.046,
        "primary": "&H00FAFAFA",
        "secondary": "&H00FAFAFA",
        "outline_colour": "&H50000000",
        "back": "&H60000000",
        "outline": 1.2,
        "shadow": 0.6,
        "tag": "",
    },
    "neon": {
        "font": "Arial",
        "size": 0.054,
        "primary": "&H00FFFFFF",
        "secondary": "&H00FFFFFF",
        "outline_colour": "&H00F16663",
        "back": "&H90000000",
        "outline": 2.8,
        "shadow": 2.2,
        "tag": "\\blur1.2",
    },
}


def _ass_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    remaining = seconds % 60
    return f"{hours}:{minutes:02d}:{remaining:05.2f}"


def _escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace("{", "\\{")
        .replace("}", "\\}")
        .replace("\n", " ")
    )


def _split_sentences(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    parts = re.split(r"(?<=[.!?…])\s+", text)
    return [part for part in parts if part.strip()]


def _wrap(text: str, limit: int = 40) -> list[str]:
    words = text.split(" ")
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if len(candidate) > limit and current:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def _cues_for_segment(
    text: str, start: float, end: float, max_chars: int
) -> list[tuple[float, float, str]]:
    sentences = _split_sentences(text) or [text]
    total_chars = sum(max(1, len(sentence)) for sentence in sentences)
    duration = max(0.2, end - start)
    cues: list[tuple[float, float, str]] = []
    cursor = start
    for sentence in sentences:
        share = max(1, len(sentence)) / total_chars
        sentence_end = min(end, cursor + duration * share)
        lines = _wrap(sentence, max_chars)
        if len(lines) > 2:
            lines = [" ".join(lines[: len(lines) // 2]), " ".join(lines[len(lines) // 2 :])]
        chunk_chars = sum(len(line) for line in lines) or 1
        chunk_cursor = cursor
        for line in lines:
            line_share = len(line) / chunk_chars
            line_end = min(sentence_end, chunk_cursor + (sentence_end - cursor) * line_share)
            cues.append((chunk_cursor, line_end, line))
            chunk_cursor = line_end
        cursor = sentence_end
    return cues


def build_ass(
    segments: list[dict[str, Any]],
    clip_start: float,
    clip_end: float,
    style: str,
    width: int,
    height: int,
) -> str:
    if style not in STYLES:
        style = "bold"
    preset = STYLES[style]
    font_size = max(18, int(height * preset["size"]))
    margin_v = int(height * 0.12)
    margin_lr = int(width * 0.08)
    header = ASS_HEADER.format(
        width=width,
        height=height,
        font=preset["font"],
        font_size=font_size,
        primary=preset["primary"],
        secondary=preset["secondary"],
        outline=preset["outline_colour"],
        back=preset["back"],
        outline_size=round(preset["outline"] * font_size / 42, 2),
        shadow=round(preset["shadow"] * font_size / 42, 2),
        margin_lr=margin_lr,
        margin_v=margin_v,
    )

    events: list[str] = []
    max_chars = max(22, int(width / (font_size * 0.55)))
    for segment in segments:
        seg_start = max(clip_start, float(segment["start"]))
        seg_end = min(clip_end, float(segment["end"]))
        if seg_end - seg_start < 0.15:
            continue
        text = str(segment.get("text", "")).strip()
        if not text:
            continue
        for cue_start, cue_end, line in _cues_for_segment(
            text, seg_start, seg_end, max_chars
        ):
            if cue_end - cue_start < 0.05:
                continue
            effect = f"{{\\fad(90,90){preset['tag']}}}"
            events.append(
                "Dialogue: 0,{start},{end},ShortMaker,,0,0,0,,{text}".format(
                    start=_ass_time(cue_start - clip_start),
                    end=_ass_time(cue_end - clip_start),
                    text=effect + _escape(line),
                )
            )
    return header + "\n".join(events) + ("\n" if events else "")


# --- Crop --------------------------------------------------------------------


def crop_dimensions(source_width: int, source_height: int) -> tuple[int, int]:
    if source_width <= 0 or source_height <= 0:
        raise RenderError("Dimensions vidéo invalides.")
    source_ratio = source_width / source_height
    target_ratio = 9 / 16
    if source_ratio > target_ratio:
        crop_height = source_height
        crop_width = int(round(crop_height * target_ratio))
    else:
        crop_width = source_width
        crop_height = int(round(crop_width / target_ratio))
    crop_width = max(2, min(source_width, crop_width // 2 * 2))
    crop_height = max(2, min(source_height, crop_height // 2 * 2))
    return crop_width, crop_height


def _clamp(value: float, low: float, high: float) -> float:
    if high < low:
        high = low
    return max(low, min(high, value))


def _piecewise(points: list[tuple[float, float]]) -> str:
    if not points:
        return "0"
    if len(points) == 1:
        return f"{points[0][1]:.2f}"
    expression = f"{points[-1][1]:.2f}"
    for index in range(len(points) - 2, -1, -1):
        t0, v0 = points[index]
        t1, v1 = points[index + 1]
        span = max(0.001, t1 - t0)
        segment = f"({v0:.2f}+({v1 - v0:.2f})*(t-{t0:.3f})/{span:.3f})"
        expression = f"if(lt(t,{t1:.3f}),{segment},{expression})"
    first_t, first_v = points[0]
    if first_t > 0:
        expression = f"if(lt(t,{first_t:.3f}),{first_v:.2f},{expression})"
    return expression


def build_crop_filter(
    track: list[dict[str, Any]],
    clip_duration: float,
    source_width: int,
    source_height: int,
    target_width: int,
    target_height: int,
    subtitle_file: str | None = None,
) -> tuple[str, int, int]:
    crop_width, crop_height = crop_dimensions(source_width, source_height)
    max_x = max(0, source_width - crop_width)
    max_y = max(0, source_height - crop_height)

    points_x: list[tuple[float, float]] = []
    points_y: list[tuple[float, float]] = []
    if track:
        for point in track:
            time = float(point.get("t", 0.0))
            if time < 0 or time > clip_duration + 0.1:
                continue
            cx = point.get("cx")
            cy = point.get("cy")
            if cx is None or cy is None:
                continue
            points_x.append((time, _clamp(cx - crop_width / 2, 0, max_x)))
            # Keep the face slightly above the middle of the frame.
            points_y.append((time, _clamp(cy - crop_height * 0.42, 0, max_y)))

    if not points_x:
        points_x = [(0.0, max_x / 2)]
        points_y = [(0.0, max_y / 2)]
    # Keep the expression compact: FFmpeg chokes on very large nested if()
    # graphs for long clips sampled every half second.
    points_x = _decimate(points_x)
    points_y = _decimate(points_y)
    if points_x[0][0] > 0:
        points_x.insert(0, (0.0, points_x[0][1]))
        points_y.insert(0, (0.0, points_y[0][1]))

    x_expression = _piecewise(points_x)
    y_expression = _piecewise(points_y)

    filters = [
        "setpts=PTS-STARTPTS",
        (
            f"crop={crop_width}:{crop_height}:x='{x_expression}':y='{y_expression}'"
        ),
        f"scale={target_width}:{target_height}:flags=lanczos",
        "setsar=1",
    ]
    if subtitle_file:
        filters.append(f"ass={subtitle_file}")
    return ",".join(filters), crop_width, crop_height


# --- Render ------------------------------------------------------------------


def _stderr_summary(stderr: bytes | None) -> str:
    lines = [
        line.strip()
        for line in (stderr or b"").decode("utf-8", errors="replace").splitlines()
        if line.strip()
    ]
    if not lines:
        return "erreur inconnue"
    # Prefer a concrete FFmpeg component error over generic sentinels.
    for line in reversed(lines):
        lowered = line.lower()
        if lowered.startswith("["):
            return line[:400]
    for line in reversed(lines):
        lowered = line.lower()
        if "conversion failed" in lowered or lowered.startswith("frame="):
            continue
        if any(word in lowered for word in ("error", "invalid", "cannot", "failed", "no such", "unable")):
            return line[:400]
    for line in reversed(lines):
        lowered = line.lower()
        if "conversion failed" in lowered or lowered.startswith("frame="):
            continue
        return line[:400]
    return lines[-1][:400]


def _decimate(points: list[tuple[float, float]], limit: int = 60) -> list[tuple[float, float]]:
    """Keep the FFmpeg crop expression small enough for long clips."""
    if len(points) <= limit:
        return points
    step = len(points) / float(limit - 1)
    picked = [points[min(len(points) - 1, int(round(index * step)))] for index in range(limit)]
    if picked[-1] != points[-1]:
        picked[-1] = points[-1]
    return picked


def render_clip(
    video_path: str | Path,
    output_path: str | Path,
    clip_start: float,
    clip_end: float,
    track: list[dict[str, Any]],
    segments: list[dict[str, Any]],
    subtitle_style: str,
    quality: str,
    progress: ProgressCallback = None,
) -> dict[str, Any]:
    video_path = Path(video_path).resolve()
    output_path = Path(output_path).resolve()
    info = probe_video(video_path)
    preset = QUALITY_PRESETS.get(quality, QUALITY_PRESETS["standard"])
    target_width = preset["width"]
    target_height = preset["height"]
    duration = max(1.0, clip_end - clip_start)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp_dir = Path(tempfile.mkdtemp(prefix="shortmaker_render_", dir=str(output_path.parent)))
    subtitle_file = None
    try:
        if subtitle_style and subtitle_style != "none":
            ass_path = temp_dir / "subtitles.ass"
            ass_path.write_text(
                build_ass(
                    segments,
                    clip_start,
                    clip_end,
                    subtitle_style,
                    target_width,
                    target_height,
                ),
                encoding="utf-8",
            )
            subtitle_file = "subtitles.ass"

        filters, crop_width, crop_height = build_crop_filter(
            track,
            duration,
            info["width"],
            info["height"],
            target_width,
            target_height,
            subtitle_file,
        )

        audio_arguments = ["-c:a", "aac", "-b:a", preset["audio"]] if info["has_audio"] else ["-an"]
        encode_arguments = [
            "-vf",
            filters,
            "-c:v",
            "libx264",
            "-preset",
            preset["preset"],
            "-crf",
            preset["crf"],
            "-pix_fmt",
            "yuv420p",
            *audio_arguments,
            "-movflags",
            "+faststart",
            "-shortest",
            str(output_path),
        ]

        def build_command(accurate_seek: bool) -> list[str]:
            seek = ["-ss", f"{clip_start:.3f}", "-t", f"{duration:.3f}"]
            if accurate_seek:
                # Decoding from the previous keyframe is slower but tolerates
                # sources with open GOPs where fast input seeking can fail.
                return ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-i", str(video_path), *seek, *encode_arguments]
            return ["ffmpeg", "-hide_banner", "-nostdin", "-y", *seek, "-i", str(video_path), *encode_arguments]

        last_error = "erreur inconnue"
        render_timeout = max(180.0, duration * 6.0)
        for accurate_seek in (False, True):
            process = subprocess.Popen(
                build_command(accurate_seek),
                cwd=str(temp_dir),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                **({"creationflags": 0x08000000} if __import__("os").name == "nt" else {}),
            )
            timed_out = False
            try:
                _, stderr = process.communicate(timeout=render_timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
                process.kill()
                _, stderr = process.communicate()
            if process.returncode == 0 and not timed_out:
                last_error = ""
                break

            last_error = (
                "délai de rendu dépassé"
                if timed_out
                else _stderr_summary(stderr)
            )
            try:
                log_path = output_path.parent / "ffmpeg_errors.log"
                with log_path.open("a", encoding="utf-8") as handle:
                    handle.write(
                        f"\n=== {output_path.name} @ {clip_start:.2f}s ({'accurate' if accurate_seek else 'fast'} seek)\n"
                    )
                    handle.write((stderr or b"").decode("utf-8", errors="replace")[-4000:])
            except OSError:
                pass
            try:
                output_path.unlink(missing_ok=True)
            except OSError:
                pass

        if last_error:
            raise RenderError(f"FFmpeg a échoué : {last_error}")
        if progress:
            progress(1.0)
    except subprocess.SubprocessError as error:
        raise RenderError(f"Rendu vidéo impossible : {error}") from error
    finally:
        for path in temp_dir.glob("*"):
            path.unlink(missing_ok=True)
        temp_dir.rmdir()

    return {
        "width": target_width,
        "height": target_height,
        "crop_width": crop_width,
        "crop_height": crop_height,
        "duration": round(duration, 3),
        "quality": quality,
    }


def estimate_bitrate(quality: str) -> float:
    preset = QUALITY_PRESETS.get(quality, QUALITY_PRESETS["standard"])
    crf = float(preset["crf"])
    # Rough estimate in bytes per second, only used to size the progress bar.
    return max(150_000.0, 12_000_000.0 / (crf - 10))
