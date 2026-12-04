"""Permanently remove locally uploaded documents and all derived screening data.

Application accounts and source-controlled rule configuration are preserved. This is
intended for resetting a development installation before sharing the project.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

from sqlalchemy import delete

# Permit ``python backend/scripts/purge_uploaded_data.py`` from the repository
# root as well as invocation from the backend directory.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database.models import (
    AuditEvent,
    Document,
    ExtractedField,
    FaceCheck,
    FieldCorrection,
    ForensicFinding,
    OfficerReview,
    RiskAssessment,
    ScreeningCase,
    ValidationResult,
)
from app.database.session import SessionLocal
from app.storage.backend import get_storage


def main() -> None:
    """Delete every local case and its input, rectified, and forensic images."""
    storage = get_storage()
    with SessionLocal() as db:
        # Delete dependent data first so this works on both SQLite and PostgreSQL.
        db.execute(delete(FieldCorrection))
        db.execute(delete(ExtractedField))
        db.execute(delete(ForensicFinding))
        db.execute(delete(ValidationResult))
        db.execute(delete(FaceCheck))
        db.execute(delete(RiskAssessment))
        db.execute(delete(OfficerReview))
        db.execute(delete(AuditEvent))
        db.execute(delete(Document))
        db.execute(delete(ScreeningCase))
        db.commit()

    # Storage uses random object names, so removing this controlled local root cannot
    # affect project source files or accounts.
    storage_root = storage.root
    if storage_root.exists():
        shutil.rmtree(storage_root)
    storage_root.mkdir(parents=True, exist_ok=True)
    print("Removed all locally uploaded documents and screening records.")


if __name__ == "__main__":
    main()
