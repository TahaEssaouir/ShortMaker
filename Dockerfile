FROM python:3.12-slim

# Installation de FFmpeg directement dans le système du conteneur
RUN apt-get update && apt-get install -y ffmpeg && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copie et installation des dépendances Python
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copie du code source
COPY . .

# Création du dossier de sortie
RUN mkdir -p output_shorts

EXPOSE 8000

# Lancement de FastAPI exposé sur toutes les interfaces réseau
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]