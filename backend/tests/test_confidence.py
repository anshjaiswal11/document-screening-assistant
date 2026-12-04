from types import SimpleNamespace

from app.core.enums import Status
from app.modules.confidence.engine import assess
from app.modules.validation.engine import CONSISTENCY, INTEGRITY, Check


def check(dimension, status):
    return Check("x", "test", dimension, "Test", status, "detail", "test")


def fields(*scores):
    return [SimpleNamespace(confidence=s, corrected_value=None) for s in scores]


def test_quality_failure_is_insufficient_not_fake_signal():
    out = assess([], [check("capture_quality", Status.FAIL)])
    assert out.level == "INSUFFICIENT"
    assert out.score == 0
    assert out.signal == "INSUFFICIENT_EVIDENCE"


def test_missing_supported_fields_has_no_misleading_numeric_score():
    out = assess([], [check("document_status", Status.INCONCLUSIVE)])
    assert out.level == "UNSUPPORTED"
    assert out.score is None
    assert out.signal == "NO_SUPPORTED_CHECKS"


def test_good_completed_evidence_is_not_authenticity_claim():
    out = assess(fields(.95, .90), [check("document_status", Status.PASS), check("information_consistency", Status.PASS)])
    assert out.level == "GOOD"
    assert out.score >= 90
    assert out.signal == "NO_CONFIGURED_FINDINGS"
    assert "does not authenticate" in out.message


def test_mismatch_is_review_signal_not_fake_verdict():
    out = assess(fields(.95), [check(CONSISTENCY, Status.FAIL)])
    assert out.signal == "POSSIBLE_TAMPER_OR_MISMATCH"
    assert "not proof" in out.message


def test_unavailable_check_lowers_evidence_level():
    out = assess(fields(.95), [check("document_status", Status.PASS), check("document_status", Status.UNAVAILABLE)])
    assert out.level == "LIMITED"
    assert any("Unavailable" in factor for factor in out.factors)
