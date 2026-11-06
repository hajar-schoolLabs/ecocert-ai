"""Business logic for Standards and StandardVersions."""
import os
import uuid
from typing import List, Optional

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.enums import StandardStatus
from app.models.standard import Standard
from app.models.standard_version import StandardVersion


# ─── Allowed upload extensions ───
ALLOWED_PDF_EXT = {".pdf"}


def _save_pdf(file: UploadFile) -> str:
    """Save an uploaded PDF to storage and return its key."""
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_PDF_EXT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File type {ext} not allowed. PDF only.",
        )
    # Read content
    content = file.file.read()
    if len(content) > settings.MAX_FILE_SIZE_MB * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File too large (max {settings.MAX_FILE_SIZE_MB} MB)",
        )
    # Generate unique key
    key = f"standards/{uuid.uuid4().hex}{ext}"
    os.makedirs(os.path.dirname(os.path.join(settings.UPLOAD_DIR, key)), exist_ok=True)
    with open(os.path.join(settings.UPLOAD_DIR, key), "wb") as f:
        f.write(content)
    return key


# ─── Standard CRUD ───
def create_standard(
    db: Session,
    payload,
    created_by: int,
    regulation_pdf: UploadFile,
) -> Standard:
    """Create a Standard + first DRAFT version (with uploaded PDF)."""
    pdf_key = _save_pdf(regulation_pdf)

    # Create Standard
    standard = Standard(
        name=payload.name,
        description=payload.description,
        sector=payload.sector,
        created_by=created_by,
    )
    try:
        db.add(standard)
        db.flush()  # get standard.id

        # Create first version (DRAFT, version_number=1)
        version = StandardVersion(
            standard_id=standard.id,
            version_number=1,
            status=StandardStatus.DRAFT,
            source_document_key=pdf_key,
        )
        db.add(version)
        db.commit()
    except Exception:
        db.rollback()
        _remove_file(pdf_key)
        raise
    db.refresh(standard)
    return standard


def get_standard(db: Session, standard_id: int) -> Standard:
    s = db.query(Standard).filter(Standard.id == standard_id).first()
    if not s:
        raise HTTPException(404, f"Standard {standard_id} not found")
    return s


def list_standards(db: Session, skip: int = 0, limit: int = 100) -> List[Standard]:
    return db.query(Standard).offset(skip).limit(limit).all()


def update_standard(db: Session, standard_id: int, payload) -> Standard:
    s = get_standard(db, standard_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(s, field, value)
    db.commit()
    db.refresh(s)
    return s


def delete_standard(db: Session, standard_id: int) -> None:
    """Delete a Standard only if ALL its versions are still in DRAFT."""
    s = get_standard(db, standard_id)
    non_draft_versions = [
        v for v in s.versions if v.status != StandardStatus.DRAFT
    ]
    if non_draft_versions:
        raise HTTPException(
            status_code=409,
            detail="Cannot delete: at least one version is published or closed",
        )
    db.delete(s)
    db.commit()


# ─── StandardVersion operations ───
def add_version(
    db: Session,
    standard_id: int,
    payload,
    regulation_pdf: UploadFile,
    created_by: int,
) -> StandardVersion:
    """Add a new DRAFT version to an existing Standard."""
    standard = get_standard(db, standard_id)
    pdf_key = _save_pdf(regulation_pdf)

    # Compute next version_number
    last_num = (
        db.query(StandardVersion)
        .filter(StandardVersion.standard_id == standard_id)
        .order_by(StandardVersion.version_number.desc())
        .first()
    )
    next_num = (last_num.version_number + 1) if last_num else 1

    version = StandardVersion(
        standard_id=standard_id,
        version_number=next_num,
        status=StandardStatus.DRAFT,
        source_document_key=pdf_key,
        scoring_rules=payload.scoring_rules,
        validated_by=created_by,
    )
    try:
        db.add(version)
        db.commit()
    except Exception:
        db.rollback()
        _remove_file(pdf_key)
        raise
    db.refresh(version)
    return version


def publish_version(
    db: Session, standard_id: int, version_number: int, validated_by: int
) -> StandardVersion:
    """Transition a version from DRAFT → PUBLISHED."""
    v = _get_version(db, standard_id, version_number)

    if v.status != StandardStatus.DRAFT:
        raise HTTPException(
            409,
            f"Version {version_number} is {v.status.value}, cannot publish",
        )
    if not v.extracted_criteria:
        raise HTTPException(
            400,
            "Cannot publish: extracted_criteria is empty (Agent 1 must run first)",
        )

    v.status = StandardStatus.PUBLISHED
    v.validated_by = validated_by
    from datetime import datetime, timezone
    v.published_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(v)
    return v


def close_version(
    db: Session, standard_id: int, version_number: int
) -> StandardVersion:
    """Transition a version from PUBLISHED → CLOSED."""
    v = _get_version(db, standard_id, version_number)
    if v.status != StandardStatus.PUBLISHED:
        raise HTTPException(
            409,
            f"Version {version_number} is {v.status.value}, can only close PUBLISHED",
        )
    v.status = StandardStatus.CLOSED
    db.commit()
    db.refresh(v)
    return v


def _get_version(
    db: Session, standard_id: int, version_number: int
) -> StandardVersion:
    v = (
        db.query(StandardVersion)
        .filter(
            StandardVersion.standard_id == standard_id,
            StandardVersion.version_number == version_number,
        )
        .first()
    )
    if not v:
        raise HTTPException(404, f"Version {version_number} not found for standard {standard_id}")
    return v


def _remove_file(key: str) -> None:
    """Remove a stored upload after a failed database transaction."""
    try:
        os.remove(os.path.join(settings.UPLOAD_DIR, key))
    except FileNotFoundError:
        pass