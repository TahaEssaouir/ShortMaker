"""Validate the persistent model cache before starting the Docker API."""
import logging

import uvicorn

from .services.face_engine import engine

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    engine.ensure_ready()
    from main import app
    uvicorn.run(app, host="0.0.0.0", port=8000)
