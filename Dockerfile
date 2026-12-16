FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/home/studio
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg fonts-liberation ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 studio \
    && install -d -o studio -g studio /app/data /app/models /app/output_shorts
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
ARG WITH_PYANNOTE=0
RUN case "$WITH_PYANNOTE" in \
    0) ;; \
    1) pip install --no-cache-dir torch==2.6.0 torchaudio==2.6.0 --index-url https://download.pytorch.org/whl/cpu \
       && pip install --no-cache-dir -r requirements.txt 'pyannote.audio==3.4.0' 'huggingface-hub<1' ;; \
    *) echo 'WITH_PYANNOTE doit valoir 0 ou 1' >&2; exit 1 ;; esac
COPY main.py .
COPY app ./app
USER studio
EXPOSE 8000
CMD ["python", "-m", "app.docker_start"]
