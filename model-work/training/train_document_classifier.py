"""Train a compact document-type router from the synthetic KYC image dataset.

This model classifies layout family only (Aadhaar, PAN, passport, election card,
or visa). It is deliberately not an authenticity or tamper-detection model.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import cv2
import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "model-work" / "datasets" / "external" / "Jwalit__kyc-document-extraction-vlm" / "data"
MODEL_PATH = ROOT / "backend" / "models" / "document_type_hog.joblib"
REPORT_PATH = ROOT / "model-work" / "evaluation" / "document_classifier_metrics.json"
CLASS_NAMES = ("aadhaar_card", "pan_card", "passport", "election_card", "visa")


def label_from_messages(messages: object) -> str | None:
    """Read only the synthetic ground-truth document type from assistant output."""
    for message in messages:
        if message.get("role") != "assistant":
            continue
        for part in list(message.get("content")):
            text = (part.get("text") or "") if isinstance(part, dict) else ""
            lowered = text.lower()
            for label in CLASS_NAMES:
                if re.search(rf"\b{re.escape(label)}\b", lowered):
                    return label
    return None


def features(image: np.ndarray) -> np.ndarray:
    """Low-resolution page layout plus colour histograms, CPU-friendly features."""
    image = np.asarray(image)
    if image.ndim == 2:
        image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    if image.shape[2] == 4:
        image = cv2.cvtColor(image, cv2.COLOR_RGBA2BGR)
    image = cv2.resize(image, (128, 80), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    # A grayscale thumbnail retains the page's broad text/photo/header layout.
    # This avoids relying on optional OpenCV HOG bindings on Windows builds.
    layout = cv2.resize(gray, (48, 32), interpolation=cv2.INTER_AREA).reshape(-1).astype(np.float32) / 255.0
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    colour = np.concatenate([np.histogram(hsv[:, :, channel], bins=16, range=(0, 256), density=True)[0] for channel in range(3)])
    return np.concatenate([layout, colour]).astype(np.float32)


def decode_image(image_value: object) -> np.ndarray | None:
    """Decode the Hugging Face parquet image representation into BGR pixels."""
    value = image_value
    array = np.asarray(value)
    if array.dtype == object and array.size == 1:
        value = array.flat[0]
    if isinstance(value, dict) and value.get("bytes"):
        return cv2.imdecode(np.frombuffer(value["bytes"], dtype=np.uint8), cv2.IMREAD_COLOR)
    array = np.asarray(value)
    return array if array.ndim >= 2 else None


def load_rows() -> tuple[np.ndarray, np.ndarray]:
    frames = [pd.read_parquet(DATA / f"{split}-00000-of-00001.parquet") for split in ("train", "test")]
    rows = pd.concat(frames, ignore_index=True)
    x, y = [], []
    for messages, image_value in zip(rows["messages"], rows["images"]):
        label = label_from_messages(messages)
        image = decode_image(image_value)
        if label is None or image is None:
            continue
        x.append(features(image))
        y.append(label)
    return np.stack(x), np.asarray(y)


def main() -> None:
    x, y = load_rows()
    x_train, x_test, y_train, y_test = train_test_split(x, y, test_size=0.2, random_state=42, stratify=y)
    model = make_pipeline(
        StandardScaler(),
        LogisticRegression(max_iter=2000, class_weight="balanced", random_state=42),
    )
    model.fit(x_train, y_train)
    predictions = model.predict(x_test)
    report = classification_report(y_test, predictions, labels=list(CLASS_NAMES), output_dict=True, zero_division=0)
    metrics = {
        "model": "grayscale layout thumbnail + HSV histogram + logistic regression",
        "purpose": "document-type routing only; not authenticity verification",
        "dataset": "Jwalit/kyc-document-extraction-vlm (synthetic)",
        "train_examples": int(len(y_train)),
        "test_examples": int(len(y_test)),
        "class_counts": dict(Counter(y)),
        "accuracy": float(accuracy_score(y_test, predictions)),
        "classification_report": report,
    }
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": model, "classes": list(CLASS_NAMES), "feature_version": "layout-hsv-v1"}, MODEL_PATH)
    REPORT_PATH.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(json.dumps({key: metrics[key] for key in ("train_examples", "test_examples", "class_counts", "accuracy")}, indent=2))


if __name__ == "__main__":
    main()
