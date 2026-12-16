"""Semantic highlight detection with OpenRouter and Google Gemini fallback."""

from __future__ import annotations

import json
import logging
import re
import threading
from typing import Any, Callable

import requests
from google import genai
from google.genai import types

from ..config import (
    GEMINI_API_KEY,
    GEMINI_FALLBACK_MODEL,
    GEMINI_RESCUE_MODEL,
    OPENROUTER_API_KEY,
    OPENROUTER_ANALYSIS_MODEL,
    PROVIDER_MAX_ATTEMPTS,
    PROVIDER_RETRY_BASE_DELAY,
    PROVIDER_TIMEOUT_SECONDS,
)
from .providers import (
    ProviderChain,
    ProviderChainError,
    ProviderError,
    is_retryable,
    response_detail,
    status_from_error,
)

logger = logging.getLogger("shortmaker.analysis")

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"


class AnalysisError(RuntimeError):
    pass


_client_instance: genai.Client | None = None
_client_lock = threading.Lock()
_gemini_unavailable: set[str] = set()
_gemini_models_lock = threading.Lock()


def _client() -> genai.Client:
    global _client_instance
    with _client_lock:
        if _client_instance is not None:
            return _client_instance
        if not GEMINI_API_KEY:
            raise AnalysisError(
                "GEMINI_API_KEY est absente du fichier .env. Ajoutez votre clé "
                "Google Gemini puis redémarrez le serveur."
            )
        _client_instance = genai.Client(api_key=GEMINI_API_KEY)
        return _client_instance


def build_analysis_transcript(
    segments: list[dict[str, Any]], max_chars: int = 20000
) -> str:
    if not segments:
        return ""
    lines: list[str] = []
    for segment in segments:
        text = str(segment.get("text", "")).strip()
        if not text:
            continue
        lines.append(
            f"[{segment.get('start', 0):.2f} - {segment.get('end', 0):.2f}] {text[:280]}"
        )
    transcript = "\n".join(lines)
    if len(transcript) <= max_chars:
        return transcript

    target = max(1, min(len(lines), max_chars // 320))
    if target == 1:
        sampled = [lines[0]]
    else:
        sampled = [lines[i * (len(lines) - 1) // (target - 1)] for i in range(target)]
    while len("\n".join(sampled)) > max_chars and len(sampled) > 1:
        sampled.pop()
    return "\n".join(sampled)


def _clean_json(raw: str) -> str:
    content = (raw or "").strip()
    if content.startswith("```json"):
        content = content[7:]
    elif content.startswith("```"):
        content = content[3:]
    if content.endswith("```"):
        content = content[:-3]
    return content.strip()


def _sanitize_highlights(
    highlights: list[dict[str, Any]], duration: float | None
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for index, item in enumerate(highlights):
        if not isinstance(item, dict):
            continue
        try:
            start = float(item.get("start_time", item.get("start", 0)))
            end = float(item.get("end_time", item.get("end", 0)))
        except (TypeError, ValueError):
            continue
        if duration:
            start = max(0.0, min(start, duration - 1))
            end = max(start + 1, min(end, duration))
        if end - start < 5:
            continue
        title = str(item.get("titre") or item.get("title") or f"Short {index + 1}")
        title = re.sub(r"[\r\n\t]+", " ", title).strip()
        title = re.sub(r"[\\/:*?\"<>|]", "", title)[:90].strip()
        try:
            score = float(item.get("score", 5))
        except (TypeError, ValueError):
            score = 5.0
        results.append(
            {
                "title": title or f"Short {index + 1}",
                "start": round(start, 3),
                "end": round(end, 3),
                "score": max(0.0, min(10.0, score)),
            }
        )
    results.sort(key=lambda item: item["start"])
    return results


def _parse_highlights(
    provider: str, raw: str, duration: float | None
) -> list[dict[str, Any]]:
    try:
        data = json.loads(_clean_json(raw))
    except (json.JSONDecodeError, TypeError) as error:
        raise ProviderError(
            provider,
            f"réponse JSON invalide : {error}",
            retryable=False,
            cause=error,
        ) from error

    if not isinstance(data, dict):
        raise ProviderError(
            provider, "la réponse doit être un objet JSON", retryable=False
        )
    shorts = data.get("shorts", [])
    if not isinstance(shorts, list):
        raise ProviderError(
            provider,
            "la propriété 'shorts' doit être une liste",
            retryable=False,
        )

    cleaned = _sanitize_highlights(shorts, duration)
    if not cleaned:
        raise ProviderError(
            provider,
            "aucun passage exploitable dans la réponse",
            retryable=False,
        )
    return cleaned


def _call_openrouter(
    prompt: str, duration: float | None
) -> list[dict[str, Any]]:
    if not OPENROUTER_API_KEY:
        raise ProviderError(
            "openrouter", "OPENROUTER_API_KEY absente", retryable=False
        )

    payload = {
        "model": OPENROUTER_ANALYSIS_MODEL,
        "messages": [
            {
                "role": "system",
                "content": "Tu réponds uniquement avec un objet JSON valide.",
            },
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
    }
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://shortmaker.local",
        "X-Title": "ShortMaker IA",
    }

    try:
        response = requests.post(
            OPENROUTER_URL,
            headers=headers,
            json=payload,
            timeout=PROVIDER_TIMEOUT_SECONDS,
        )
    except requests.Timeout as error:
        raise ProviderError(
            "openrouter",
            f"délai dépassé ({PROVIDER_TIMEOUT_SECONDS:.0f} s)",
            retryable=True,
            cause=error,
        ) from error
    except requests.RequestException as error:
        raise ProviderError(
            "openrouter",
            f"erreur réseau : {error}",
            retryable=True,
            cause=error,
        ) from error

    if response.status_code >= 400:
        raise ProviderError(
            "openrouter",
            f"HTTP {response.status_code} : {response_detail(response)}",
            status=response.status_code,
        )

    try:
        data = response.json()
    except ValueError as error:
        raise ProviderError(
            "openrouter",
            "réponse non JSON",
            retryable=False,
            status=response.status_code,
            cause=error,
        ) from error

    if not isinstance(data, dict):
        raise ProviderError(
            "openrouter", "réponse JSON inattendue", retryable=False
        )
    if data.get("error"):
        raise ProviderError(
            "openrouter",
            f"réponse en échec : {response_detail(response)}",
            retryable=False,
        )

    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as error:
        raise ProviderError(
            "openrouter",
            "réponse sans contenu exploitable",
            retryable=False,
            cause=error,
        ) from error

    if isinstance(content, list):
        content = "".join(
            str(part.get("text", ""))
            for part in content
            if isinstance(part, dict)
        )
    if not isinstance(content, str) or not content.strip():
        raise ProviderError(
            "openrouter", "réponse vide", retryable=False
        )
    return _parse_highlights("openrouter", content, duration)


def _gemini_models() -> list[str]:
    with _gemini_models_lock:
        unavailable = set(_gemini_unavailable)
    models: list[str] = []
    # Nom : Gemini 3.5 Flash
    # Rôle : modèle Gemini de secours si le premier modèle est indisponible.
    # Code : gemini-3.5-flash (GEMINI_RESCUE_MODEL)
    # Description : prend le relais dans la chaîne Gemini après une réponse 404.
    for model in (GEMINI_FALLBACK_MODEL, GEMINI_RESCUE_MODEL):
        if model and model not in models and model not in unavailable:
            models.append(model)
    return models


def _call_gemini(prompt: str, duration: float | None) -> list[dict[str, Any]]:
    models = _gemini_models()
    if not models:
        raise ProviderError(
            "gemini",
            "aucun modèle Gemini disponible",
            retryable=False,
        )

    last_error: Exception | None = None
    for model in models:
        try:
            response = _client().models.generate_content(
                model=model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.2,
                    response_mime_type="application/json",
                ),
            )
        except Exception as error:
            if isinstance(error, ProviderError):
                raise
            status = status_from_error(error)
            if status == 404:
                with _gemini_models_lock:
                    _gemini_unavailable.add(model)
                last_error = error
                logger.warning(
                    "Analyse: modèle Gemini '%s' indisponible (HTTP 404), "
                    "bascule vers le modèle de secours.",
                    model,
                )
                continue
            raise ProviderError(
                "gemini",
                f"modèle '{model}' : {error}",
                retryable=is_retryable(error),
                status=status,
                cause=error,
            ) from error

        return _parse_highlights(
            "gemini", getattr(response, "text", "") or "", duration
        )

    raise ProviderError(
        "gemini",
        f"aucun modèle Gemini disponible ({last_error})",
        retryable=False,
        cause=last_error,
    )


def _analysis_providers() -> list[tuple[str, Callable[..., list[dict[str, Any]]]]]:
    providers: list[tuple[str, Callable[..., list[dict[str, Any]]]]] = []

    if OPENROUTER_API_KEY:
        providers.append(("openrouter", _call_openrouter))
    else:
        logger.info(
            "Analyse: OpenRouter non configuré (OPENROUTER_API_KEY absente)."
        )

    if GEMINI_API_KEY:
        providers.append(("gemini", _call_gemini))
    else:
        logger.info(
            "Analyse: Gemini non configuré (GEMINI_API_KEY absente)."
        )

    return providers


def analyze_transcription(
    segments: list[dict[str, Any]], duration: float | None = None
) -> list[dict[str, Any]]:
    text_to_analyze = build_analysis_transcript(segments)
    if not text_to_analyze:
        raise AnalysisError("La transcription est vide, impossible d'analyser la vidéo.")

    if duration and duration < 180:
        minimum, maximum = 8, max(15, min(30, int(duration * 0.7)))
    else:
        minimum, maximum = 25, 60

    prompt = f"""
Tu es un monteur vidéo expert spécialisé dans les formats courts (TikTok,
Reels, YouTube Shorts). Analyse la transcription horodatée d'une vidéo longue.

Détecte entre 25 et 40 moments forts de {minimum} à {maximum} secondes. Privilégie
les anecdotes complètes, les punchlines, les révélations, les émotions fortes et
les explications autonomes. Chaque extrait doit avoir un début et une fin
cohérents, sans couper une phrase en plein milieu.

Réponds UNIQUEMENT avec un objet JSON valide de la forme :
{{"shorts": [{{"titre": "titre accrocheur court", "start_time": 12.5,
"end_time": 45.0, "score": 8.5}}]}}

Règles :
- "score" est une note de potentiel viral entre 0 et 10.
- Pas de guillemets, sauts de ligne ni caractères spéciaux dans les titres.
- Les temps sont en secondes et doivent exister dans la transcription.
- Ne renvoie aucun texte avant ou après le JSON.

Transcription :
{text_to_analyze}
"""

    providers = _analysis_providers()
    if not providers:
        raise AnalysisError(
            "Aucun fournisseur d'analyse configuré. Renseignez "
            "OPENROUTER_API_KEY ou GEMINI_API_KEY."
        )

    chain = ProviderChain(
        providers,
        operation="Analyse",
        logger=logger,
        attempts=PROVIDER_MAX_ATTEMPTS,
        base_delay=PROVIDER_RETRY_BASE_DELAY,
    )
    try:
        return chain.call(prompt, duration)
    except ProviderChainError as error:
        raise AnalysisError(f"Échec de l'analyse IA : {error}") from error
