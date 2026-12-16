"""Highlight selection: combine LLM score, speech and face evidence."""

from __future__ import annotations

import re
from typing import Any

from ..config import MIN_TARGET_FACE_RATIO, MIN_TARGET_SPEECH_RATIO
from .tracking import coverage


def _clip(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def _overlap(start_a: float, end_a: float, start_b: float, end_b: float) -> float:
    return max(0.0, min(end_a, end_b) - max(start_a, start_b))


def speaker_face_affinity(
    segments: list[dict[str, Any]], track: list[dict[str, Any]]
) -> dict[str, float]:
    """For each speaker, the share of their speaking time where the target face shows."""
    if not track:
        return {}
    totals: dict[str, float] = {}
    visible: dict[str, float] = {}
    for segment in segments:
        speaker = segment.get("speaker", "S1")
        duration = max(0.0, segment["end"] - segment["start"])
        if duration <= 0:
            continue
        totals[speaker] = totals.get(speaker, 0.0) + duration
        visible[speaker] = visible.get(speaker, 0.0) + duration * coverage(
            track, segment["start"], segment["end"]
        )
    return {
        speaker: visible[speaker] / totals[speaker]
        for speaker in totals
        if totals[speaker] > 0
    }


def pick_target_speaker(
    segments: list[dict[str, Any]], track: list[dict[str, Any]]
) -> tuple[str | None, dict[str, float]]:
    affinity = speaker_face_affinity(segments, track)
    if not affinity:
        return None, {}
    best = max(affinity.items(), key=lambda item: item[1])
    return best[0], affinity


def target_speech_ratio(
    segments: list[dict[str, Any]], start: float, end: float, speaker: str | None
) -> float:
    duration = max(0.1, end - start)
    if speaker is None:
        return _clip(
            sum(
                _overlap(start, end, segment["start"], segment["end"])
                for segment in segments
            )
            / duration
        )
    covered = sum(
        _overlap(start, end, segment["start"], segment["end"])
        for segment in segments
        if segment.get("speaker") == speaker
    )
    return _clip(covered / duration)


def trim_to_speaker(
    start: float, end: float, segments: list[dict[str, Any]], speaker: str
) -> tuple[float, float]:
    matching = [
        segment
        for segment in segments
        if segment.get("speaker") == speaker
        and _overlap(start, end, segment["start"], segment["end"]) > 0
    ]
    if not matching:
        return start, end
    return (
        max(start, min(segment["start"] for segment in matching) - 0.25),
        min(end, max(segment["end"] for segment in matching) + 0.35),
    )


def _dedupe(items: list[dict[str, Any]], ratio: float = 0.55) -> list[dict[str, Any]]:
    selected: list[dict[str, Any]] = []
    for item in sorted(items, key=lambda entry: entry["final_score"], reverse=True):
        conflict = False
        for other in selected:
            overlap = _overlap(item["start"], item["end"], other["start"], other["end"])
            shortest = min(item["end"] - item["start"], other["end"] - other["start"])
            if shortest > 0 and overlap / shortest > ratio:
                conflict = True
                break
        if not conflict:
            selected.append(item)
    return selected


def _title_from_text(text: str) -> str:
    words = re.sub(r"\s+", " ", text).strip().split(" ")
    title = " ".join(words[:9]).strip(" .,!?:;")
    return title[:70] or "Moment fort"


def fallback_highlights(
    segments: list[dict[str, Any]],
    speaker: str | None,
    count: int,
    min_duration: float = 20.0,
    max_duration: float = 58.0,
) -> list[dict[str, Any]]:
    """Build candidates from the diarized speech when the LLM finds nothing."""
    usable = [
        segment
        for segment in segments
        if (speaker is None or segment.get("speaker") == speaker)
        and segment.get("text", "").strip()
    ]
    if not usable:
        usable = [segment for segment in segments if segment.get("text", "").strip()]
    if not usable:
        return []

    span = max(0.0, usable[-1]["end"] - usable[0]["start"])
    target = max(min_duration, min(max_duration, span / max(1, count)))

    candidates: list[dict[str, Any]] = []
    index = 0
    while index < len(usable):
        start = usable[index]["start"]
        end = usable[index]["end"]
        text = usable[index]["text"]
        cursor = index + 1
        while cursor < len(usable) and usable[cursor]["start"] - end < 2.5:
            if usable[cursor]["end"] - start > max_duration:
                break
            end = usable[cursor]["end"]
            text += " " + usable[cursor]["text"]
            cursor += 1
            if end - start >= target:
                break
        if end - start >= min_duration * 0.6:
            candidates.append(
                {
                    "title": _title_from_text(text),
                    "start": round(max(0.0, start - 0.2), 3),
                    "end": round(end + 0.3, 3),
                    "score": 6.5,
                }
            )
        index = max(cursor, index + 1)
    candidates.sort(key=lambda item: item["score"], reverse=True)
    return candidates[: max(count * 3, count)]


def _enrich(
    candidates: list[dict[str, Any]],
    segments: list[dict[str, Any]],
    track: list[dict[str, Any]],
    mode: str,
    target_speaker: str | None,
    duration: float,
    min_duration: float,
) -> list[dict[str, Any]]:
    enriched: list[dict[str, Any]] = []
    for candidate in candidates:
        start = max(0.0, float(candidate["start"]))
        end = min(duration, float(candidate["end"]))
        if mode == "face" and target_speaker:
            start, end = trim_to_speaker(start, end, segments, target_speaker)
        if end - start < min_duration:
            continue

        face_ratio = coverage(track, start, end) if track else 0.0
        speech_ratio = target_speech_ratio(
            segments, start, end, target_speaker if mode == "face" else None
        )
        llm_score = _clip(float(candidate.get("score", 5)) / 10.0)

        if mode == "face":
            final = 0.45 * llm_score + 0.30 * face_ratio + 0.25 * speech_ratio
        else:
            final = 0.70 * llm_score + 0.20 * face_ratio + 0.10 * speech_ratio

        enriched.append(
            {
                "title": candidate.get("title") or "Moment fort",
                "start": round(start, 3),
                "end": round(end, 3),
                "score": round(float(candidate.get("score", 5)), 1),
                "llm_score": llm_score,
                "face_ratio": round(face_ratio, 3),
                "speech_ratio": round(speech_ratio, 3),
                "final_score": round(final, 4),
            }
        )
    return enriched


def select_highlights(
    candidates: list[dict[str, Any]],
    segments: list[dict[str, Any]],
    track: list[dict[str, Any]],
    mode: str,
    target_speaker: str | None,
    count: int,
    duration: float,
) -> list[dict[str, Any]]:
    min_duration = 8.0 if duration < 180 else 12.0
    max_duration = 30.0 if duration < 180 else 58.0
    speaker = target_speaker if mode == "face" else None

    pool = list(candidates)
    if not pool:
        pool = fallback_highlights(
            segments, speaker, count, min_duration, max_duration
        )

    enriched = _enrich(
        pool, segments, track, mode, target_speaker, duration, min_duration
    )
    if len(enriched) < count:
        # Top up with speech-based candidates so the requested number of Shorts
        # is always honoured when the video is long enough.
        extras = _enrich(
            fallback_highlights(
                segments, speaker, count, min_duration, max_duration
            ),
            segments,
            track,
            mode,
            target_speaker,
            duration,
            min_duration,
        )
        enriched.extend(extras)
    if not enriched:
        # The LLM sometimes returns clips that are too short or out of range.
        pool = fallback_highlights(
            segments, speaker, count, min_duration, max_duration
        )
        enriched = _enrich(
            pool, segments, track, mode, target_speaker, duration, min_duration
        )
    if not enriched:
        return []

    pool = enriched
    if mode == "face":
        strict = [
            item
            for item in enriched
            if item["face_ratio"] >= MIN_TARGET_FACE_RATIO
            and item["speech_ratio"] >= MIN_TARGET_SPEECH_RATIO
        ]
        relaxed = [
            item
            for item in enriched
            if item["face_ratio"] >= MIN_TARGET_FACE_RATIO * 0.5
            and item["speech_ratio"] >= MIN_TARGET_SPEECH_RATIO * 0.5
        ]
        if len(strict) >= count:
            pool = strict
        elif len(relaxed) >= count:
            pool = relaxed
        else:
            pool = [item for item in enriched if item["face_ratio"] > 0.05] or enriched

    selected = _dedupe(pool)
    selected = selected[:count]
    selected.sort(key=lambda item: item["start"])
    return selected
