"""Non-regression: the compression module follows ShortMaker's hosting limits."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi import FastAPI

from app.compressor import router
from app.compressor.config import DATA_DIR, MAX_UPLOAD_BYTES, settings
from app.compressor.routes import compress


class CompressorTests(unittest.TestCase):
    def test_upload_limits_match_studio(self) -> None:
        self.assertEqual(settings.max_upload_size, MAX_UPLOAD_BYTES)
        self.assertEqual(settings.chunk_size, 8 * 1024 * 1024)
        self.assertEqual(settings.storage_dir, DATA_DIR / "compressor")

    def test_routes_are_namespaced(self) -> None:
        app = FastAPI()
        app.include_router(router)
        paths = set(app.openapi()["paths"]) | {route.path for route in compress.router.routes}
        self.assertIn("/api/compressor/videos/upload", paths)
        self.assertIn("/api/compressor/jobs/start", paths)
        self.assertIn("/api/ws/compressor/{job_id}", paths)
        for path in paths:
            self.assertTrue(path.startswith(("/api/compressor/", "/api/ws/compressor/")), path)


if __name__ == "__main__":
    unittest.main()
