"""Validate the model cache before starting the Docker API."""
import logging
import os

import uvicorn

from .services.face_engine import engine

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    engine.ensure_ready()
    from main import app

    # Render injects PORT. Local Docker keeps the historical port 8000.
    port = int(os.getenv("PORT") or os.getenv("SHORTMAKER_PORT") or "8000")
    uvicorn.run(app, host="0.0.0.0", port=port)
