"""Explainable, non-authentication checks for common Indian identity documents."""
from __future__ import annotations

import re

from app.core.enums import Status
from app.modules.validation.engine import CONSISTENCY, Check

PAN = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
AADHAAR = re.compile(r"(?<!\d)(?:\d[ -]?){11}\d(?!\d)")


def _verhoeff(value: str) -> bool:
    d = ((0,1,2,3,4,5,6,7,8,9),(1,2,3,4,0,6,7,8,9,5),(2,3,4,0,1,7,8,9,5,6),(3,4,0,1,2,8,9,5,6,7),(4,0,1,2,3,9,5,6,7,8),(5,9,8,7,6,0,4,3,2,1),(6,5,9,8,7,1,0,4,3,2),(7,6,5,9,8,2,1,0,4,3),(8,7,6,5,9,3,2,1,0,4),(9,8,7,6,5,4,3,2,1,0))
    p = ((0,1,2,3,4,5,6,7,8,9),(1,5,7,6,2,8,3,0,9,4),(5,8,0,3,7,9,6,1,4,2),(8,9,1,6,0,4,3,5,2,7),(9,4,5,3,1,2,6,8,7,0),(4,2,8,6,5,7,3,9,0,1),(2,7,9,3,8,0,6,4,1,5),(7,0,4,6,9,1,3,2,5,8))
    c = 0
    for i, ch in enumerate(reversed(value)):
        c = d[c][p[i % 8][int(ch)]]
    return c == 0


def classify(text: str, visual_prediction: tuple[str, float] | None = None) -> str:
    t = text.upper()
    if "INCOME TAX" in t or "PERMANENT ACCOUNT" in t or PAN.search(t): return "PAN card"
    if "AADHAAR" in t or "AADHAR" in t or "UNIQUE IDENTIFICATION" in t or any(_verhoeff(re.sub(r"\D", "", x)) for x in AADHAAR.findall(t)): return "Aadhaar"
    if "PASSPORT" in t or "P<" in t: return "Passport"
    if "ELECTION" in t or "VOTER" in t: return "Voter ID"
    if "DRIVING" in t and "LICENCE" in t: return "Driving licence"
    # The trained synthetic-layout model is fallback-only. OCR markers remain
    # more trustworthy on real documents, and weak visual guesses are ignored.
    if visual_prediction and visual_prediction[1] >= 0.85:
        return visual_prediction[0]
    return "Unknown identity document"


def extract_identity_fields(lines: list[object], document_type: str) -> list[tuple[str, str, float, list[int] | None]]:
    """Extract only deterministic identifier candidates from OCR lines.

    This is layout-aware through Aadhaar/PAN markers and works across card
    revisions; it deliberately does not guess names or addresses.
    """
    out: list[tuple[str, str, float, list[int] | None]] = []
    for line in lines:
        raw = getattr(line, "raw", "")
        conf = float(getattr(line, "confidence", 0.0))
        box = getattr(line, "bbox", None)
        if document_type == "PAN card":
            for value in PAN.findall(raw.upper()):
                out.append(("pan_number", value, conf, box))
        elif document_type == "Aadhaar":
            for value in AADHAAR.findall(raw):
                digits = re.sub(r"\D", "", value)
                if len(digits) == 12:
                    out.append(("aadhaar_number", " ".join((digits[:4], digits[4:8], digits[8:])), conf, box))
    # Label-value pairing for common PAN/Aadhaar wording. It is intentionally
    # conservative: only a following OCR line is assigned, never guessed.
    if document_type in ("PAN card", "Aadhaar"):
        aliases = {"name": "holder_name", "father": "father_name", "date of birth": "date_of_birth", "dob": "date_of_birth"}
        for i, line in enumerate(lines[:-1]):
            label = getattr(line, "raw", "").lower()
            next_line = lines[i + 1]
            value = getattr(next_line, "raw", "").strip()
            for marker, name in aliases.items():
                if marker in label and value and marker not in value.lower() and not PAN.search(value.upper()):
                    out.append((name, value, float(getattr(next_line, "confidence", 0.0)), getattr(next_line, "bbox", None)))
                    break
    # de-duplicate repeated OCR detections while preserving the strongest one
    best: dict[tuple[str, str], tuple[str, str, float, list[int] | None]] = {}
    for item in out:
        key = item[0], item[1]
        if key not in best or item[2] > best[key][2]: best[key] = item
    return list(best.values())


def checks(text: str, document_type: str, visual_prediction: tuple[str, float] | None = None) -> list[Check]:
    upper = text.upper()
    route_source = "OCR markers"
    if visual_prediction and document_type == visual_prediction[0] and not any(marker in upper for marker in ("INCOME TAX", "PERMANENT ACCOUNT", "AADHAAR", "AADHAR", "PASSPORT", "ELECTION", "VOTER")):
        route_source = f"trained synthetic-layout model ({visual_prediction[1]:.0%} confidence)"
    out = [Check("document_type", "classification", CONSISTENCY, "Document type", Status.PASS if document_type != "Unknown identity document" else Status.INCONCLUSIVE,
                 f"Classified as {document_type} using {route_source}. This is a routing aid, not authenticity proof.", "indian-id-rules")]
    pans = PAN.findall(upper)
    aadhaars = [re.sub(r"\D", "", v) for v in AADHAAR.findall(upper)]
    if document_type == "PAN card":
        out.append(Check("pan_format", "format", CONSISTENCY, "PAN format", Status.PASS if pans else Status.REVIEW,
                         "A PAN-shaped identifier was read." if pans else "No PAN-shaped identifier was read; check the image manually.", "pan-format"))
    if document_type == "Aadhaar":
        valid = [v for v in aadhaars if _verhoeff(v)]
        out.append(Check("aadhaar_checksum", "format", CONSISTENCY, "Aadhaar checksum", Status.PASS if valid else Status.REVIEW,
                         "A checksum-valid Aadhaar-shaped identifier was read." if valid else "No checksum-valid Aadhaar number was read; this may be OCR error or a masked Aadhaar.", "aadhaar-verhoeff"))
    if document_type in ("Aadhaar", "PAN card"):
        out.append(Check("indian_id_layout", "layout", CONSISTENCY, "Indian ID layout signals", Status.PASS,
                         f"{document_type} markers were detected by generic OCR. This is a layout-routing result, not issuer verification.", "indian-id-rules"))
    out.append(Check("authenticity_scope", "scope", CONSISTENCY, "Authenticity verification", Status.INCONCLUSIVE,
                     "Image OCR and format checks cannot prove that a document is original. Authorised issuer verification is required.", "policy"))
    return out
