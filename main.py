import os
import re
import shutil
import json
import time
import tempfile
import zipfile
from urllib.parse import quote
import ffmpeg
from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from groq import Groq
from google import genai
from google.genai import types
from dotenv import load_dotenv

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware # Ajoute cet import
import json
import time

app = FastAPI()


# Ajoute ce bloc pour autoriser les requêtes du frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Chargement des variables d'environnement (.env)
load_dotenv()

# Initialisation de l'application FastAPI
app = FastAPI(title="ShortMaker API", description="Moteur de découpage automatique de podcasts")

# Autoriser Next.js (frontend) à communiquer avec FastAPI (backend)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"], 
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialisation du client Groq
groq_client = Groq(api_key=os.getenv("GROQ_API_KEY"))
gemini_client = (
    genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    if os.getenv("GEMINI_API_KEY")
    else None
)

# Les vidéos générées restent dans un cache temporaire du système jusqu'à leur
# copie dans le dossier choisi avec « Tout télécharger ».
OUTPUT_DIR = os.path.join(tempfile.gettempdir(), "shortmaker_output")
os.makedirs(OUTPUT_DIR, exist_ok=True)
app.mount("/generated-shorts", StaticFiles(directory=OUTPUT_DIR), name="generated-shorts")

def safe_folder_name(filename: str) -> str:
    """Construit un nom de dossier sûr à partir du nom de la vidéo."""
    name = os.path.splitext(os.path.basename(filename))[0]
    safe_name = re.sub(r"[^A-Za-z0-9À-ÿ _-]", "", name).strip()
    return safe_name.replace(" ", "_") or "video"

@app.get("/download-shorts/{folder_name}")
async def download_shorts(folder_name: str):
    """Regroupe les shorts d'une vidéo dans une archive téléchargeable."""
    if os.path.basename(folder_name) != folder_name:
        raise HTTPException(status_code=400, detail="Nom de dossier invalide")

    folder_path = os.path.abspath(os.path.join(OUTPUT_DIR, folder_name))
    output_root = os.path.abspath(OUTPUT_DIR)
    if not folder_path.startswith(output_root + os.sep) or not os.path.isdir(folder_path):
        raise HTTPException(status_code=404, detail="Dossier de shorts introuvable")

    archive_path = os.path.join(OUTPUT_DIR, f"{folder_name}.zip")
    try:
        with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as archive:
            for filename in os.listdir(folder_path):
                file_path = os.path.join(folder_path, filename)
                if os.path.isfile(file_path) and filename.lower().endswith(".mp4"):
                    archive.write(file_path, arcname=os.path.join(folder_name, filename))
    except OSError as error:
        raise HTTPException(status_code=500, detail=f"Impossible de créer l'archive : {error}")

    return FileResponse(
        archive_path,
        media_type="application/zip",
        filename=f"{folder_name}.zip",
    )

def extract_audio(video_path: str, output_audio_path: str):
    """Extrait et compresse fortement l'audio pour respecter la limite des 25MB de l'API Groq."""
    try:
        (
            ffmpeg
            .input(video_path)
            .output(
                output_audio_path, 
                acodec='libmp3lame', 
                ab='32k',      # Bitrate très bas pour réduire le poids
                ac=1,          # Passage en Mono
                ar='16000'     # Fréquence idéale pour Whisper
            )
            .overwrite_output()
            .run(capture_stdout=True, capture_stderr=True)
        )
        return True
    except ffmpeg.Error as e:
        raise Exception(f"Erreur FFmpeg (Extraction) : {e.stderr.decode()}")

def transcribe_audio(audio_path: str):
    """Transcrit l'audio via l'API Groq (Ultra rapide) et retourne les segments chronométrés."""
    try:
        with open(audio_path, "rb") as file:
            file_name = os.path.basename(audio_path)
            transcription = groq_client.audio.transcriptions.create(
                file=(file_name, file.read()),
                model="whisper-large-v3",
                response_format="verbose_json",
            )
        
        segments = []
        if isinstance(transcription, dict):
            raw_segments = transcription.get("segments", [])
        else:
            raw_segments = getattr(transcription, "segments", [])
            
        for segment in raw_segments:
            segments.append({
                "start": segment.get("start", 0) if isinstance(segment, dict) else getattr(segment, "start", 0),
                "end": segment.get("end", 0) if isinstance(segment, dict) else getattr(segment, "end", 0),
                "text": segment.get("text", "").strip() if isinstance(segment, dict) else getattr(segment, "text", "").strip()
            })
        return segments
    except Exception as e:
        print(f"\n❌ ERREUR GROQ : {str(e)}\n")
        raise e

def build_analysis_transcript(transcription_segments, max_chars: int = 18000) -> str:
    """Construit une transcription compacte en conservant la couverture temporelle."""
    if not transcription_segments:
        return ""

    lines = []
    for segment in transcription_segments:
        text = str(segment.get("text", "")).strip()
        if not text:
            continue
        text = text[:280]
        lines.append(
            f"[{segment.get('start', 0)} - {segment.get('end', 0)}] {text}"
        )

    transcript = "\n".join(lines)
    if len(transcript) <= max_chars:
        return transcript

    target_line_count = max(1, min(len(lines), max_chars // 320))
    if target_line_count == 1:
        sampled_lines = [lines[0]]
    else:
        sampled_lines = [
            lines[index * (len(lines) - 1) // (target_line_count - 1)]
            for index in range(target_line_count)
        ]
    while len("\n".join(sampled_lines)) > max_chars and len(sampled_lines) > 1:
        sampled_lines = sampled_lines[:-1]

    return "\n".join(sampled_lines)

def analyze_transcription_with_gemini(transcription_segments):
    """Demande à Gemini d'identifier les meilleurs moments de la transcription."""
    if gemini_client is None:
        raise Exception(
            "GEMINI_API_KEY est absente du fichier .env. "
            "Ajoutez votre clé Google Gemini puis redémarrez le serveur."
        )

    text_to_analyze = build_analysis_transcript(transcription_segments)
    if not text_to_analyze:
        raise Exception("La transcription est vide, impossible d'analyser le podcast.")

    if len(text_to_analyze) < sum(
        len(str(seg.get("text", ""))) for seg in transcription_segments
    ):
        print(
            f"⚠️ Transcription réduite à {len(text_to_analyze)} caractères "
            "pour respecter la limite de tokens."
        )

    prompt = """
    Tu es un monteur vidéo expert. Analyse la transcription de ce podcast.
    Détecte les 30 à 40 meilleurs segments (entre 30 et 60 secondes).
    Concentre-toi sur les anecdotes, débats ou punchlines.
    
    Réponds avec un objet JSON contenant une liste nommée "shorts".
    Dans les titres, n'utilise ni guillemets ni caractères de nouvelle ligne.
    
    Chaque short doit avoir :
    - "titre": un titre accrocheur (sans caractères spéciaux, utilisable comme nom de fichier)
    - "start_time": le temps de début exact en secondes (nombre)
    - "end_time": le temps de fin exact en secondes (nombre)
    - "score": une note de viralité sur 10
    
    Transcription à analyser :
    """
    prompt += f"\n{text_to_analyze}"

    chosen_model = os.getenv("GEMINI_ANALYSIS_MODEL", "gemini-2.5-flash")
    fallback_model = os.getenv("GEMINI_FALLBACK_MODEL", "").strip()
    models_to_try = [chosen_model]
    if fallback_model and fallback_model != chosen_model:
        models_to_try.append(fallback_model)

    try:
        for attempt in range(2):
            response = None
            last_model_error = None
            for model in models_to_try:
                for retry in range(3):
                    try:
                        response = gemini_client.models.generate_content(
                            model=model,
                            contents=prompt,
                            config=types.GenerateContentConfig(
                                temperature=0.2,
                                response_mime_type="application/json",
                            ),
                        )
                        break
                    except Exception as model_error:
                        last_model_error = model_error
                        error_text = str(model_error)
                        is_temporary = (
                            "503" in error_text
                            or "UNAVAILABLE" in error_text
                            or "429" in error_text
                            or "RESOURCE_EXHAUSTED" in error_text
                        )
                        if not is_temporary or retry == 2:
                            break
                        wait_seconds = 2 ** (retry + 1)
                        print(
                            f"⚠️ Modèle Gemini temporairement indisponible. "
                            f"Nouvelle tentative dans {wait_seconds}s..."
                        )
                        time.sleep(wait_seconds)
                if response is not None:
                    break

            if response is None:
                raise last_model_error or Exception(
                    "Gemini n'a retourné aucune réponse."
                )

            raw_content = response.text or ""
            clean_content = raw_content.strip()
            if clean_content.startswith("```json"):
                clean_content = clean_content[7:]
            if clean_content.startswith("```"):
                clean_content = clean_content[3:]
            if clean_content.endswith("```"):
                clean_content = clean_content[:-3]

            try:
                json_response = json.loads(clean_content.strip())
                shorts = json_response.get("shorts", [])
                if not isinstance(shorts, list):
                    raise ValueError("La propriété JSON 'shorts' doit être une liste.")
                return shorts
            except (json.JSONDecodeError, ValueError) as parse_error:
                if attempt == 0:
                    print(
                        "⚠️ Réponse JSON Gemini invalide, nouvelle tentative "
                        "avec une consigne renforcée."
                    )
                    prompt = (
                        f"{prompt}\n\nIMPORTANT : la réponse précédente était invalide. "
                        "Réponds uniquement avec un objet JSON valide contenant shorts."
                    )
                    continue
                raise parse_error
        
    except Exception as e:
        # Affichage clair de l'erreur dans ton terminal
        print(f"\n❌ ERREUR GEMINI (Analyse IA - Étape 3) : {str(e)}\n")
        raise Exception(f"Échec de l'analyse IA : {str(e)}")

def cut_video(input_video_path: str, start_time: float, end_time: float, output_path: str):
    """Découpe la vidéo dans le temps et applique un recadrage paysage (16:9)."""
    try:
        source = ffmpeg.input(input_video_path, ss=start_time, to=end_time)
        video = (
            source.video
            # iw*9/16 calcule la hauteur exacte pour un ratio paysage 16:9.
            .filter('crop', 'iw', 'iw*9/16')
        )
        audio = source.audio

        (
            ffmpeg
            .output(
                video,
                audio,
                output_path,
                vcodec='libx264',
                acodec='aac',
                audio_bitrate='128k',
                pix_fmt='yuv420p',
                movflags='+faststart'
            )
            .overwrite_output()
            .run(capture_stdout=True, capture_stderr=True)
        )
    except ffmpeg.Error as e:
        print(f"❌ Erreur lors de la coupe de {output_path}: {e.stderr.decode()}")
        raise Exception(f"Erreur FFmpeg lors de la création de {output_path}")

@app.post("/process-podcast/")
async def process_podcast(file: UploadFile = File(...)):
    if not file.filename.endswith('.mp4'):
        raise HTTPException(status_code=400, detail="Veuillez fournir un fichier .mp4")

    # Noms de fichiers temporaires standardisés pour éviter les bugs avec l'arabe ou les espaces
    temp_video_path = "./temp_video_source.mp4"
    audio_path = "./temp_audio_extracted.mp3"

    # Sauvegarde temporaire du fichier vidéo uploadé
    with open(temp_video_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    
    # 1. Extraction Audio
    print("1/4 - Extraction audio...")
    try:
        extract_audio(temp_video_path, audio_path)
    except Exception as e:
        print(f"\n❌ ERREUR FFMPEG (Étape 1) : {str(e)}\n")
        raise HTTPException(status_code=500, detail=str(e))
        
    # 2. Transcription Whisper via Groq
    print("2/4 - Transcription Whisper (Groq) en cours...")
    try:
        transcription_segments = transcribe_audio(audio_path)
    except Exception as e:
        print(f"\n❌ ERREUR GROQ (Étape 2) : {str(e)}\n")
        raise HTTPException(status_code=500, detail=f"Erreur Whisper: {str(e)}")

    # 3. Analyse Gemini
    print("3/4 - Analyse par Google Gemini IA...")
    try:
        best_shorts = analyze_transcription_with_gemini(transcription_segments)
    except Exception as e:
        print(f"\n❌ ERREUR (Étape 3) : {str(e)}\n")
        raise HTTPException(status_code=500, detail=str(e))

    # 4. Découpage vidéo automatisé
    print(f"4/4 - Découpage de {len(best_shorts)} shorts avec FFmpeg...")
    generated_files = []
    video_folder_name = safe_folder_name(file.filename)
    video_output_dir = os.path.join(OUTPUT_DIR, video_folder_name)
    os.makedirs(video_output_dir, exist_ok=True)
    
    for index, short in enumerate(best_shorts):
        safe_title = "".join(c for c in short['titre'] if c.isalnum() or c in (' ', '_')).replace(' ', '_')
        output_filename = os.path.join(
            video_output_dir,
            f"short_{index + 1}_{safe_title}.mp4",
        )
        
        cut_video(temp_video_path, short['start_time'], short['end_time'], output_filename)
        
        generated_files.append({
            "titre": short['titre'],
            "fichier": (
                f"/generated-shorts/{quote(video_folder_name)}/"
                f"{quote(os.path.basename(output_filename))}"
            ),
            "score": short['score']
        })

    # Nettoyage des fichiers temporaires
    if os.path.exists(audio_path):
        os.remove(audio_path)
    if os.path.exists(temp_video_path):
        os.remove(temp_video_path)

    return {
        "status": "success", 
        "total_shorts_generated": len(generated_files),
        "shorts": generated_files,
        "video_folder_name": video_folder_name,
        "download_url": f"/download-shorts/{quote(video_folder_name)}",
    }