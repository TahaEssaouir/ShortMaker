import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import requests

from app.services.face_engine import FaceEngineError, _download


class ModelCacheTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.model = Path(self.directory.name) / "test.onnx"
        self.digest = hashlib.sha256(b"model").hexdigest()

    @patch("app.services.face_engine.requests.get")
    def test_replaces_corrupt_file_once_then_uses_cache(self, get):
        self.model.write_bytes(b"old")
        response = MagicMock()
        response.iter_content.return_value = [b"mo", b"del"]
        get.return_value.__enter__.return_value = response
        for _ in range(2):
            _download("https://example.test/model", self.model, self.digest)
        get.assert_called_once()
        self.assertEqual(self.model.read_bytes(), b"model")

    @patch("app.services.face_engine.requests.get")
    def test_bad_download_is_not_published(self, get):
        get.return_value.__enter__.return_value.iter_content.return_value = [b"invalid"]
        with self.assertRaisesRegex(FaceEngineError, "SHA-256"):
            _download("https://example.test/model", self.model, self.digest)
        self.assertEqual(list(self.model.parent.iterdir()), [])

    @patch("app.services.face_engine.requests.get", side_effect=requests.ConnectionError)
    def test_offline_empty_cache(self, get):
        with self.assertRaisesRegex(FaceEngineError, "test.onnx"):
            _download("https://example.test/model", self.model, self.digest)
        self.assertFalse(self.model.exists())
