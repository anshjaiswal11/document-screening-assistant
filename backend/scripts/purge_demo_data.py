"""Remove synthetic demo cases and generated samples without touching uploads."""
from __future__ import annotations

import shutil

from sqlalchemy import delete, select

from app.audit.service import _hash, _row, log_event
from app.core.config import get_settings
from app.database.models import (AuditEvent, Document, ExtractedField, FaceCheck, FieldCorrection, ForensicFinding,
                                 OfficerReview, RiskAssessment, ScreeningCase, ValidationResult)
from app.database.session import SessionLocal
from app.storage.backend import get_storage


def main() -> None:
    storage, settings = get_storage(), get_settings()
    with SessionLocal() as db:
        case_ids = list(db.execute(select(ScreeningCase.id).where(ScreeningCase.capture_source == "demo-sample")).scalars())
        if not case_ids:
            print("No demo cases found.")
            return
        docs = list(db.execute(select(Document).where(Document.case_id.in_(case_ids))).scalars())
        doc_ids = [d.id for d in docs]
        field_ids = list(db.execute(select(ExtractedField.id).where(ExtractedField.document_id.in_(doc_ids))).scalars()) if doc_ids else []
        keys = [key for d in docs for key in (d.storage_key, d.rectified_key, d.heatmap_key) if key]
        if field_ids:
            db.execute(delete(FieldCorrection).where(FieldCorrection.field_id.in_(field_ids)))
        if doc_ids:
            db.execute(delete(ExtractedField).where(ExtractedField.document_id.in_(doc_ids)))
            db.execute(delete(ForensicFinding).where(ForensicFinding.document_id.in_(doc_ids)))
            db.execute(delete(ValidationResult).where(ValidationResult.document_id.in_(doc_ids)))
        db.execute(delete(FaceCheck).where(FaceCheck.case_id.in_(case_ids)))
        db.execute(delete(ValidationResult).where(ValidationResult.case_id.in_(case_ids)))
        db.execute(delete(RiskAssessment).where(RiskAssessment.case_id.in_(case_ids)))
        db.execute(delete(OfficerReview).where(OfficerReview.case_id.in_(case_ids)))
        db.execute(delete(AuditEvent).where(AuditEvent.case_id.in_(case_ids)))
        db.execute(delete(Document).where(Document.case_id.in_(case_ids)))
        db.execute(delete(ScreeningCase).where(ScreeningCase.id.in_(case_ids)))
        db.commit()
        # Explicit removal changes predecessor links; rebuild retained history.
        previous = "GENESIS"
        for event in db.execute(select(AuditEvent).order_by(AuditEvent.seq)).scalars():
            event.prev_hash = previous
            event.event_hash = _hash(previous, _row(event))
            previous = event.event_hash
        db.commit()
        log_event(db, "system", "demo_data.purged", metadata={"cases_removed": len(case_ids), "uploads_preserved": True})
    for key in keys:
        path = storage._path(key)
        if path.exists():
            path.unlink()
    if settings.synthetic_dir.exists():
        shutil.rmtree(settings.synthetic_dir)
    print(f"Removed {len(case_ids)} demo cases and generated samples. Uploaded cases were preserved.")


if __name__ == "__main__":
    main()
