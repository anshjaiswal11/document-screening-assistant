"""Explainable evidence-confidence and review-signal policy."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from app.core.enums import Status
from app.modules.validation.engine import Check, CONSISTENCY, INTEGRITY

MODEL_VERSION = "evidence-confidence-policy@1.0.0"


@dataclass(frozen=True)
class EvidenceConfidence:
    level: str  # UNSUPPORTED | INSUFFICIENT | LIMITED | GOOD
    score: int | None  # evidence coverage score, never a probability of authenticity
    signal: str  # NO_SUPPORTED_CHECKS | INSUFFICIENT_EVIDENCE | POSSIBLE_TAMPER_OR_MISMATCH | REVIEW_NEEDED | NO_CONFIGURED_FINDINGS
    message: str
    factors: list[str]


def assess(fields: Iterable[object], checks: Iterable[Check]) -> EvidenceConfidence:
    """Assess evidence quality using OCR confidence and completed check status.

    ``fields`` only needs ``confidence`` and ``corrected_value`` attributes,
    making this policy straightforward to test and independent of persistence.
    """
    rows = list(checks)
    field_rows = list(fields)
    quality_failed = any(c.dimension == "capture_quality" and c.status in (Status.FAIL, Status.INCONCLUSIVE) for c in rows)
    unresolved = [c for c in rows if c.status in (Status.INCONCLUSIVE, Status.UNAVAILABLE)]
    hard_findings = [c for c in rows if c.dimension in (INTEGRITY, CONSISTENCY) and c.status == Status.FAIL]
    review_findings = [c for c in rows if c.status == Status.REVIEW]

    if quality_failed:
        return EvidenceConfidence(
            "INSUFFICIENT", 0, "INSUFFICIENT_EVIDENCE",
            "Capture quality did not support a reliable assessment. Recapture the document; no authenticity conclusion is made.",
            ["Capture-quality gate failed"],
        )
    if not field_rows:
        return EvidenceConfidence(
            "UNSUPPORTED", None, "NO_SUPPORTED_CHECKS",
            "No supported structured fields were extracted for this document type. A numeric confidence score would be misleading; no authenticity conclusion is made.",
            ["Document layout has no configured template", "No readable structured field was available for validation"],
        )

    # Officer-corrected fields are treated as confirmed input for coverage only;
    # the raw OCR confidence remains visible in the field-level evidence.
    values = [1.0 if getattr(f, "corrected_value", None) is not None else float(getattr(f, "confidence", 0.0)) for f in field_rows]
    mean_confidence = sum(values) / len(values)
    low_fields = sum(v < 0.80 for v in values)
    completed = [c for c in rows if c.status not in (Status.INCONCLUSIVE, Status.UNAVAILABLE, Status.NOT_APPLICABLE)]
    coverage = len(completed) / max(1, len(rows))
    score = round(100 * (0.70 * mean_confidence + 0.30 * coverage))
    factors = [f"Mean field-reading confidence: {mean_confidence:.0%}", f"Completed checks: {len(completed)}/{len(rows)}"]
    if low_fields:
        factors.append(f"Fields below 80% confidence: {low_fields}")
    if unresolved:
        factors.append(f"Unavailable or inconclusive checks: {len(unresolved)}")

    if mean_confidence < 0.80 or low_fields or unresolved:
        level = "LIMITED"
    else:
        level = "GOOD"

    if hard_findings:
        signal = "POSSIBLE_TAMPER_OR_MISMATCH"
        message = "Deterministic integrity or data-consistency checks found a discrepancy. This is a review signal, not proof that the document is fake."
    elif review_findings:
        signal = "REVIEW_NEEDED"
        message = "A review-aid indicator needs officer assessment. It is not proof that the document is fake."
    elif unresolved:
        signal = "NO_CONFIGURED_FINDINGS"
        message = "No configured finding was raised, but some checks could not be completed; authenticity is not established."
    else:
        signal = "NO_CONFIGURED_FINDINGS"
        message = "No configured finding was raised. This supports routine review only; it does not authenticate the document."
    return EvidenceConfidence(level, score, signal, message, factors)
