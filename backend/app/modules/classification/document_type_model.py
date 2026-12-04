"""Optional trained visual document-type router.

The artifact is trained on synthetic layouts. It is a secondary routing aid:
OCR markers always take precedence and this module never verifies authenticity.
"""
from __future__ import annotations

import threading
from pathlib import Path

import cv2
import numpy as np

MODEL_PATH = Path(__file__).resolve().parents[3] / "models" / "document_type_hog.joblib"
_artifact = None
_lock = threading.Lock()

DISPLAY_NAMES = {
    "aadhaar_card": "Aadhaar",
    "pan_card": "PAN card",
    "passport": "Passport",
    "election_card": "Voter ID",
    "visa": "Visa",
}


def _features(image: np.ndarray) -> np.ndarray:
    image = cv2.resize(image, (128, 80), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    layout = cv2.resize(gray, (48, 32), interpolation=cv2.INTER_AREA).reshape(-1).astype(np.float32) / 255.0
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    colour = np.concatenate([np.histogram(hsv[:, :, channel], bins=16, range=(0, 256), density=True)[0] for channel in range(3)])
    return np.concatenate([layout, colour]).astype(np.float32)


def _load():
    global _artifact
    with _lock:
        if _artifact is None and MODEL_PATH.exists():
            import joblib
            _artifact = joblib.load(MODEL_PATH)
    return _artifact


def predict(image: np.ndarray) -> tuple[str, float] | None:
    """Return (friendly document type, probability), or None when unavailable."""
    artifact = _load()
    if artifact is None or image is None:
        return None
    model = artifact["model"]
    probabilities = model.predict_proba([_features(image)])[0]
    idx = int(np.argmax(probabilities))
    label = str(model.classes_[idx])
    return DISPLAY_NAMES.get(label, label), float(probabilities[idx])
