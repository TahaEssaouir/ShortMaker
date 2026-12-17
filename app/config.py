"""Central configuration for the ShortMaker backend.

All paths are resolved from the repository root so the application behaves the
same whether it is started from the CLI, an IDE or Docker.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = Path(os.getenv("SHORTMAKER_DATA_DIR", BASE_DIR / "data")).resolve()
UPLOAD_DIR = DATA_DIR / "uploads"
PROFILE_DIR = DATA_DIR / "profiles"
TMP_DIR = DATA_DIR / "tmp"
MODEL_DIR = Path(os.getenv("SHORTMAKER_MODEL_DIR", BASE_DIR / "models")).resolve()
OUTPUT_DIR = Path(os.getenv("SHORTMAKER_OUTPUT_DIR", BASE_DIR / "output_shorts")).resolve()
DB_PATH = DATA_DIR / "shortmaker.db"

for directory in (DATA_DIR, UPLOAD_DIR, PROFILE_DIR, TMP_DIR, MODEL_DIR, OUTPUT_DIR):
    directory.mkdir(parents=True, exist_ok=True)

# --- Processing limits -------------------------------------------------------
MAX_UPLOAD_BYTES = int(os.getenv("SHORTMAKER_MAX_UPLOAD_MB", "10240")) * 1024 * 1024
MAX_PROFILE_PHOTOS = 5
MIN_PROFILE_PHOTOS = 3
MAX_PHOTO_BYTES = int(os.getenv("SHORTMAKER_MAX_PHOTO_MB", "12")) * 1024 * 1024

# --- Face engine -------------------------------------------------------------
# Nom : YuNet Face Detection
# Rôle : modèle local de détection des visages dans les images vidéo.
# Code : face_detection_yunet_2023mar.onnx
# Description : localise les visages avant leur suivi et le recadrage.
YUNET_URL = (
    "https://huggingface.co/opencv/face_detection_yunet/resolve/3cc26e7f1014a5ee5d74a42acee58bafc9d0a310/"
    "face_detection_yunet_2023mar.onnx"
)
# Nom : SFace Face Recognition
# Rôle : modèle local de reconnaissance et de comparaison des visages.
# Code : face_recognition_sface_2021dec.onnx
# Description : calcule une empreinte faciale comparée aux profils de référence.
SFACE_URL = (
    "https://huggingface.co/opencv/face_recognition_sface/resolve/3d7082438a6e4551e840c9b2bb60b71e8da4b524/"
    "face_recognition_sface_2021dec.onnx"
)
YUNET_PATH = MODEL_DIR / "face_detection_yunet_2023mar.onnx"
SFACE_PATH = MODEL_DIR / "face_recognition_sface_2021dec.onnx"

# SFace cosine similarity threshold recommended by OpenCV is 0.363.
FACE_MATCH_THRESHOLD = float(os.getenv("SHORTMAKER_FACE_THRESHOLD", "0.363"))
FACE_DETECTION_SCORE = float(os.getenv("SHORTMAKER_FACE_SCORE", "0.7"))
FACE_SAMPLE_FPS = float(os.getenv("SHORTMAKER_FACE_SAMPLE_FPS", "1.0"))
FACE_MIN_SIZE = int(os.getenv("SHORTMAKER_FACE_MIN_SIZE", "80"))
FACE_MIN_BLUR = float(os.getenv("SHORTMAKER_FACE_MIN_BLUR", "35"))
# Maximum gap (seconds) during which the last known face position is reused.
FACE_MAX_GAP = float(os.getenv("SHORTMAKER_FACE_MAX_GAP", "2.0"))
# How far (in face widths) the target may move between two samples.
FACE_MAX_JUMP = float(os.getenv("SHORTMAKER_FACE_MAX_JUMP", "2.5"))

# --- Audio / diarization -----------------------------------------------------
DIARIZATION_SPEAKERS = int(os.getenv("SHORTMAKER_DIARIZATION_SPEAKERS", "0"))
MIN_TARGET_FACE_RATIO = float(os.getenv("SHORTMAKER_MIN_FACE_RATIO", "0.45"))
MIN_TARGET_SPEECH_RATIO = float(os.getenv("SHORTMAKER_MIN_SPEECH_RATIO", "0.45"))

# --- AI providers ------------------------------------------------------------
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
# Nom : Whisper Large V3
# Rôle : modèle principal de transcription audio via Groq.
# Code : whisper-large-v3
# Description : convertit l'audio en segments de texte horodatés.
GROQ_TRANSCRIPTION_MODEL = os.getenv(
    "GROQ_TRANSCRIPTION_MODEL", "whisper-large-v3"
).strip()

CLOUDFLARE_ACCOUNT_ID = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
CLOUDFLARE_API_TOKEN = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
# Nom : Whisper (Cloudflare Workers AI)
# Rôle : modèle de secours pour la transcription après Groq.
# Code : @cf/openai/whisper
# Description : produit du texte et des horodatages via l'API Workers AI.
CLOUDFLARE_WHISPER_MODEL = os.getenv(
    "CLOUDFLARE_WHISPER_MODEL", "@cf/openai/whisper"
).strip()

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
# Nom : OpenRouter Free (route de modèles)
# Rôle : route principale pour l'analyse des moments forts.
# Code : openrouter/free
# Description : sélectionne un modèle gratuit disponible sur OpenRouter.
OPENROUTER_ANALYSIS_MODEL = os.getenv(
    "OPENROUTER_ANALYSIS_MODEL", "openrouter/free"
).strip()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
# Nom : Gemini 2.5 Flash
# Rôle : premier modèle d'analyse du fournisseur de secours Gemini.
# Code : gemini-2.5-flash (GEMINI_FALLBACK_MODEL)
# Description : analyse la transcription et propose les moments forts en JSON.
GEMINI_FALLBACK_MODEL = os.getenv(
    "GEMINI_FALLBACK_MODEL",
    os.getenv("GEMINI_ANALYSIS_MODEL", "gemini-2.5-flash"),
).strip()
# Nom : Gemini 3.5 Flash
# Rôle : modèle de secours si le modèle Gemini principal n'est plus disponible.
GEMINI_RESCUE_MODEL = os.getenv(
    "GEMINI_RESCUE_MODEL", "gemini-3.5-flash"
).strip()
GEMINI_ANALYSIS_MODEL = GEMINI_FALLBACK_MODEL

# Shared retry/backoff settings for the provider chains.
PROVIDER_MAX_ATTEMPTS = max(1, int(os.getenv("PROVIDER_MAX_ATTEMPTS", "3")))
PROVIDER_RETRY_BASE_DELAY = max(
    0.0, float(os.getenv("PROVIDER_RETRY_BASE_DELAY", "2"))
)
PROVIDER_TIMEOUT_SECONDS = max(
    1.0, float(os.getenv("PROVIDER_TIMEOUT_SECONDS", "180"))
)

# --- Server -----------------------------------------------------------------
ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "SHORTMAKER_ALLOWED_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000,http://localhost:3001",
    ).split(",")
    if origin.strip()
]

# --- Render presets ----------------------------------------------------------
QUALITY_PRESETS = {
    "draft": {"width": 720, "height": 1280, "crf": "26", "preset": "veryfast", "audio": "128k"},
    "standard": {"width": 1080, "height": 1920, "crf": "23", "preset": "medium", "audio": "160k"},
    "high": {"width": 1080, "height": 1920, "crf": "19", "preset": "slow", "audio": "192k"},
}

SUBTITLE_STYLES = {"bold", "minimal", "neon", "none"}

MAX_HIGHLIGHTS = {3, 5, 10, 20}
