"""Face detection and recognition built on OpenCV's YuNet + SFace models.

YuNet finds the faces, SFace turns an aligned face crop into a 128 dimension
embedding. Two embeddings are compared with cosine similarity; OpenCV's
recommended threshold for SFace is 0.363.

The module downloads its ONNX models on first use (a few hundred kilobytes for
YuNet, ~37 MB for SFace) and works fully offline afterwards.
"""

from __future__ import annotations

import hashlib
import io
import logging
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import requests

from ..config import (
    FACE_DETECTION_SCORE,
    FACE_MIN_BLUR,
    FACE_MIN_SIZE,
    SFACE_PATH,
    SFACE_URL,
    YUNET_PATH,
    YUNET_URL,
)


class FaceEngineError(RuntimeError):
    """Raised when the face engine cannot be initialised or used."""


@dataclass
class DetectedFace:
    x: int
    y: int
    width: int
    height: int
    score: float
    raw: np.ndarray

    @property
    def area(self) -> int:
        return self.width * self.height

    @property
    def center(self) -> tuple[float, float]:
        return (self.x + self.width / 2, self.y + self.height / 2)


def _download(url: str, destination: Path, expected_hash: str) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_file():
        with destination.open("rb") as handle:
            if hashlib.file_digest(handle, "sha256").hexdigest() == expected_hash:
                logging.info("Cache confirmé : %s", destination.name)
                return
    logging.info("Téléchargement de %s", destination.name)
    tmp_path = None
    try:
        with requests.get(url, stream=True, timeout=(15, 90)) as response:
            response.raise_for_status()
            with tempfile.NamedTemporaryFile(dir=destination.parent, suffix=".part", delete=False) as handle:
                tmp_path = Path(handle.name)
                digest = hashlib.sha256()
                for chunk in response.iter_content(256 * 1024):
                    handle.write(chunk)
                    digest.update(chunk)
        if digest.hexdigest() != expected_hash:
            raise FaceEngineError(f"SHA-256 incorrect pour {destination.name}")
        tmp_path.replace(destination)
    except requests.RequestException as exc:
        raise FaceEngineError(
            f"Téléchargement impossible pour {destination.name}. Vérifiez la connexion "
            f"à Hugging Face ou restaurez le volume models. {type(exc).__name__}"
        ) from exc
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


def load_image(path: str | Path) -> np.ndarray | None:
    """Read an image with support for non-ASCII Windows paths."""
    try:
        data = np.fromfile(str(path), dtype=np.uint8)
    except OSError:
        return None
    if data.size == 0:
        return None
    return cv2.imdecode(data, cv2.IMREAD_COLOR)


class FaceEngine:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._detector: cv2.FaceDetectorYN | None = None
        self._recognizer: cv2.FaceRecognizerSF | None = None
        self._ready = False
        self._error: str | None = None

    # -- lifecycle ----------------------------------------------------------
    @property
    def ready(self) -> bool:
        return self._ready

    @property
    def error(self) -> str | None:
        return self._error

    def ensure_ready(self) -> None:
        with self._lock:
            if self._ready:
                return
            try:
                _download(YUNET_URL, YUNET_PATH, "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4")
                _download(SFACE_URL, SFACE_PATH, "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79")
                self._detector = cv2.FaceDetectorYN.create(
                    str(YUNET_PATH), "", (320, 320), FACE_DETECTION_SCORE, 0.3, 5000
                )
                self._recognizer = cv2.FaceRecognizerSF.create(str(SFACE_PATH), "")
                self._ready = True
                self._error = None
            except Exception as error:  # pragma: no cover - depends on the host
                self._error = f"Moteur de reconnaissance faciale indisponible : {error}"
                raise FaceEngineError(self._error) from error

    # -- detection ----------------------------------------------------------
    def detect(self, image: np.ndarray) -> list[DetectedFace]:
        self.ensure_ready()
        assert self._detector is not None
        height, width = image.shape[:2]
        if width < 32 or height < 32:
            return []
        with self._lock:
            self._detector.setInputSize((width, height))
            _, faces = self._detector.detect(image)
        results: list[DetectedFace] = []
        if faces is None:
            return results
        for face in faces:
            if face is None or len(face) < 15:
                continue
            x, y, w, h = (int(round(value)) for value in face[:4])
            if w <= 4 or h <= 4:
                continue
            x = max(0, x)
            y = max(0, y)
            w = min(w, width - x)
            h = min(h, height - y)
            results.append(
                DetectedFace(
                    x=x,
                    y=y,
                    width=w,
                    height=h,
                    score=float(face[14]),
                    raw=np.asarray(face, dtype=np.float32),
                )
            )
        results.sort(key=lambda item: item.area, reverse=True)
        return results

    def embedding(self, image: np.ndarray, face: DetectedFace) -> np.ndarray:
        self.ensure_ready()
        assert self._recognizer is not None
        with self._lock:
            aligned = self._recognizer.alignCrop(image, face.raw)
            feature = self._recognizer.feature(aligned)
        vector = np.asarray(feature, dtype=np.float32).reshape(-1)
        norm = float(np.linalg.norm(vector))
        if norm <= 0:
            raise FaceEngineError("Empreinte faciale invalide (vecteur nul).")
        return vector / norm

    @staticmethod
    def similarity(left: np.ndarray, right: np.ndarray) -> float:
        return float(np.dot(left, right))

    # -- profile validation -------------------------------------------------
    def analyse_reference(self, path: str | Path) -> dict[str, Any]:
        """Validate one reference photo and return its embedding + thumbnail."""
        image = load_image(path)
        if image is None:
            return {"ok": False, "error": "Image illisible ou corrompue."}

        height, width = image.shape[:2]
        if min(width, height) < FACE_MIN_SIZE:
            return {
                "ok": False,
                "error": f"Image trop petite ({width}×{height} px).",
            }

        try:
            faces = self.detect(image)
        except FaceEngineError as error:
            return {"ok": False, "error": str(error)}

        if not faces:
            return {
                "ok": False,
                "error": "Aucun visage détecté. Utilisez une photo nette, de face et bien éclairée.",
            }

        face = faces[0]
        if min(face.width, face.height) < FACE_MIN_SIZE:
            return {
                "ok": False,
                "error": (
                    "Le visage est trop petit dans l'image. Rapprochez la photo "
                    f"(minimum {FACE_MIN_SIZE} px sur le visage)."
                ),
            }

        roi = image[
            face.y : face.y + face.height,
            face.x : face.x + face.width,
        ]
        grey = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        blur_score = float(cv2.Laplacian(grey, cv2.CV_64F).var())
        if blur_score < FACE_MIN_BLUR:
            return {
                "ok": False,
                "error": "Photo trop floue. Utilisez une image plus nette.",
                "blur": round(blur_score, 1),
            }

        try:
            embedding = self.embedding(image, face)
        except FaceEngineError as error:
            return {"ok": False, "error": str(error)}

        return {
            "ok": True,
            "embedding": embedding.tolist(),
            "face": {
                "x": face.x,
                "y": face.y,
                "width": face.width,
                "height": face.height,
                "score": round(face.score, 4),
            },
            "blur": round(blur_score, 1),
            "extra_faces": max(0, len(faces) - 1),
            "thumbnail": self._face_thumbnail(image, face),
        }

    @staticmethod
    def _face_thumbnail(image: np.ndarray, face: DetectedFace) -> bytes:
        side = int(max(face.width, face.height) * 1.8)
        center_x = face.x + face.width // 2
        center_y = face.y + face.height // 2
        left = max(0, center_x - side // 2)
        top = max(0, center_y - side // 2)
        right = min(image.shape[1], left + side)
        bottom = min(image.shape[0], top + side)
        crop = image[top:bottom, left:right]
        if crop.size == 0:
            crop = image
        thumbnail = cv2.resize(crop, (256, 256), interpolation=cv2.INTER_AREA)
        ok, encoded = cv2.imencode(".jpg", thumbnail, [cv2.IMWRITE_JPEG_QUALITY, 88])
        if not ok:
            raise FaceEngineError("Impossible de créer la miniature du visage.")
        return encoded.tobytes()

    @staticmethod
    def average_embedding(embeddings: list[list[float]]) -> np.ndarray:
        matrix = np.asarray(embeddings, dtype=np.float32)
        mean = matrix.mean(axis=0)
        norm = float(np.linalg.norm(mean))
        if norm <= 0:
            raise FaceEngineError("Empreintes faciales incohérentes.")
        return mean / norm

    @staticmethod
    def decode_image(data: bytes) -> np.ndarray | None:
        buffer = np.frombuffer(data, dtype=np.uint8)
        if buffer.size == 0:
            return None
        return cv2.imdecode(buffer, cv2.IMREAD_COLOR)

    @staticmethod
    def encode_jpeg(image: np.ndarray, quality: int = 88) -> bytes:
        ok, encoded = cv2.imencode(
            ".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, quality]
        )
        if not ok:
            raise FaceEngineError("Encodage JPEG impossible.")
        return io.BytesIO(encoded.tobytes()).getvalue()


engine = FaceEngine()
