"""Business logic for Standards and StandardVersions."""
import logging
import os
import uuid
# from pathlib import Path, PureWindowsPath
# from typing import List, Optional
from pathlib import Path  # PureWindowsPath moved to app/core/storage.py
from typing import List  # Optional was unused

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.application import Application
from app.models.criterion import Criterion
from app.models.criterion_result import CriterionResult
# from app.models.enums import StandardStatus
from app.models.enums import DocumentType, StandardStatus
from app.models.required_document import RequiredDocument
from app.models.standard import Standard
from app.models.standard_version import StandardVersion
from app.schemas.criterion import CriterionInput
from app.core.storage import StoragePathError, resolve_storage_path

logger = logging.getLogger(__name__)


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
    """Delete an unused draft standard and only its unreferenced PDF files."""
    s = get_standard(db, standard_id)
    versions = (
        db.query(StandardVersion)
        .filter(StandardVersion.standard_id == standard_id)
        .all()
    )
    if any(version.status != StandardStatus.DRAFT for version in versions):
        raise HTTPException(
            status_code=409,
            # detail=(
            #     "Suppression refusée : au moins une version n’est pas en "
            #     "brouillon."
            # ),
            detail="Deletion refused: at least one version is not a draft.",
        )

    version_ids = [version.id for version in versions]
    if version_ids and db.query(Application.id).filter(
        Application.standard_version_id.in_(version_ids)
    ).first():
        raise HTTPException(
            status_code=409,
            # detail=(
            #     "Suppression refusée : une ou plusieurs demandes "
            #     "référencent une version de cette norme."
            # ),
            detail=(
                "Deletion refused: one or more requests use a version "
                "of this standard."
            ),
        )

    criterion_ids = []
    if version_ids:
        criterion_ids = [
            row[0]
            for row in db.query(Criterion.id)
            .filter(Criterion.standard_version_id.in_(version_ids))
            .all()
        ]
    if criterion_ids and db.query(CriterionResult.id).filter(
        CriterionResult.criterion_id.in_(criterion_ids)
    ).first():
        raise HTTPException(
            status_code=409,
            # detail=(
            #     "Suppression refusée : des résultats d’analyse référencent "
            #     "les critères de cette norme."
            # ),
            detail=(
                "Deletion refused: analysis results use the criteria "
                "of this standard."
            ),
        )

    pdf_files = {
        version.source_document_key: _stored_pdf_path(version.source_document_key)
        for version in versions
        if version.source_document_key
    }

    try:
        if version_ids:
            db.query(RequiredDocument).filter(
                RequiredDocument.standard_version_id.in_(version_ids)
            ).delete(synchronize_session=False)
            db.query(Criterion).filter(
                Criterion.standard_version_id.in_(version_ids)
            ).delete(synchronize_session=False)
            db.query(StandardVersion).filter(
                StandardVersion.id.in_(version_ids)
            ).delete(synchronize_session=False)
        db.delete(s)
        db.commit()
    except Exception:
        db.rollback()
        raise

    failed_files = []
    for key, path in pdf_files.items():
        still_referenced = (
            db.query(StandardVersion.id)
            .filter(StandardVersion.source_document_key == key)
            .first()
        )
        if still_referenced or not path.exists():
            continue
        try:
            path.unlink()
        except OSError:
            logger.exception("Could not remove unreferenced standard PDF %s", key)
            failed_files.append(key)

    if failed_files:
        raise HTTPException(
            status_code=500,
            # detail=(
            #     "La norme a été supprimée, mais le nettoyage d’un ou "
            #     "plusieurs PDF a échoué. Vérifiez le stockage."
            # ),
            detail=(
                "The standard was deleted, but one or more PDF files "
                "could not be removed. Check the storage."
            ),
        )


def get_standard_version(
    db: Session, standard_id: int, version_number: int
) -> StandardVersion:
    version = (
        db.query(StandardVersion)
        .filter(
            StandardVersion.standard_id == standard_id,
            StandardVersion.version_number == version_number,
        )
        .first()
    )
    if not version:
        raise HTTPException(
            status_code=404,
            # detail=f"Version {version_number} introuvable pour la norme {standard_id}.",
            detail=f"Version {version_number} not found for standard {standard_id}.",
        )
    return version


def get_standard_version_pdf_path(
    db: Session, standard_id: int, version_number: int
) -> Path:
    version = get_standard_version(db, standard_id, version_number)
    if not version.source_document_key:
        raise HTTPException(
            status_code=404,
            # detail="Aucun PDF original n’est associé à cette version.",
            detail="This version has no original PDF.",
        )
    path = _stored_pdf_path(version.source_document_key)
    if path.is_symlink() or not path.is_file():
        raise HTTPException(
            status_code=404,
            # detail="Le PDF original de cette version est introuvable.",
            detail="The original PDF of this version was not found.",
        )
    return path


def replace_validated_criteria(
    db: Session,
    standard_id: int,
    version_number: int,
    criteria: List[CriterionInput],
) -> List[Criterion]:
    version = get_standard_version(db, standard_id, version_number)
    if version.status != StandardStatus.DRAFT:
        raise HTTPException(
            status_code=409,
            # detail="Les critères d’une version publiée ou clôturée ne peuvent pas être modifiés.",
            detail="The criteria of a published or closed version cannot be changed.",
        )
    if not version.extracted_criteria:
        raise HTTPException(
            status_code=409,
            # detail="Lancez d’abord l’extraction avant de valider les critères.",
            detail="Run the extraction before validating the criteria.",
        )

    existing_ids = [
        row[0]
        for row in db.query(Criterion.id)
        .filter(Criterion.standard_version_id == version.id)
        .all()
    ]
    if existing_ids and db.query(CriterionResult.id).filter(
        CriterionResult.criterion_id.in_(existing_ids)
    ).first():
        raise HTTPException(
            status_code=409,
            # detail="Ces critères sont déjà référencés par des résultats d’analyse.",
            detail="These criteria are already used by analysis results.",
        )

    try:
        db.query(Criterion).filter(
            Criterion.standard_version_id == version.id
        ).delete(synchronize_session=False)
        db.add_all(
            [
                Criterion(
                    standard_version_id=version.id,
                    **criterion.model_dump(),
                )
                for criterion in criteria
            ]
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return (
        db.query(Criterion)
        .filter(Criterion.standard_version_id == version.id)
        .order_by(Criterion.id)
        .all()
    )


# ─── StandardVersion operations ───
def add_version(
    db: Session,
    standard_id: int,
    payload,
    regulation_pdf: UploadFile,
    created_by: int,
) -> StandardVersion:
    """Add a new DRAFT version to an existing Standard."""
    # standard = get_standard(db, standard_id)
    get_standard(db, standard_id)  # 404 if the standard does not exist (the value was unused)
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
    # Without required_document rows a factory could submit a request with no file,
    # and Agent 2 would then fail. The list follows the criteria of Agent 1.
    _add_default_required_documents(db, v)
    db.commit()
    db.refresh(v)
    return v


def _add_default_required_documents(db: Session, v: StandardVersion) -> None:
    """Documents a factory must upload for this version, unless they are already set.

    Emission report and sensor logs are always required (Agents 2 and 3). The permit
    is required unless Agent 1 found permit_required = false; the inspection report is
    required only when Agent 1 found inspection_required = true (otherwise optional).
    """
    exists = db.query(RequiredDocument.id).filter(
        RequiredDocument.standard_version_id == v.id
    ).first()
    if exists:
        return
    criteria = v.extracted_criteria or {}
    rules = {
        DocumentType.EMISSION: True,
        DocumentType.SENSORS: True,
        DocumentType.PERMIT: criteria.get("permit_required") is not False,
        DocumentType.INSPECTION: criteria.get("inspection_required") is True,
    }
    for document_type, required in rules.items():
        db.add(RequiredDocument(standard_version_id=v.id, document_type=document_type,
                                is_required=required))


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


# Old copy, kept for reference (now app/core/storage.resolve_storage_path):
# def _stored_pdf_path(key: str) -> Path:
#     relative_path = Path(key)
#     windows_path = PureWindowsPath(key)
#     if (
#         relative_path.is_absolute()
#         or windows_path.is_absolute()
#         or ".." in relative_path.parts
#         or ".." in windows_path.parts
#     ):
#         raise HTTPException(
#             status_code=500,
#             # detail="Le chemin du PDF enregistré est invalide.",
#             detail="The stored PDF path is invalid.",
#         )
#
#     storage_root = Path(settings.UPLOAD_DIR).resolve()
#     file_path = storage_root / relative_path
#     resolved_path = file_path.resolve()
#     if os.path.commonpath((str(storage_root), str(resolved_path))) != str(storage_root):
#         raise HTTPException(
#             status_code=500,
#             # detail="Le chemin du PDF enregistré sort du stockage autorisé.",
#             detail="The stored PDF path is outside the allowed storage.",
#         )
#     current_path = storage_root
#     for part in relative_path.parts:
#         current_path = current_path / part
#         if current_path.is_symlink():
#             raise HTTPException(
#                 status_code=500,
#                 # detail="Le chemin du PDF enregistré contient un lien symbolique.",
#                 detail="The stored PDF path contains a symbolic link.",
#             )
#     return file_path


def _stored_pdf_path(key: str) -> Path:
    """Path of a stored standard PDF; an unsafe key is a server error (500)."""
    try:
        return resolve_storage_path(key)
    except StoragePathError as error:
        detail = ("The stored PDF path contains a symbolic link." if "symbolic" in str(error)
                  else "The stored PDF path is invalid.")
        raise HTTPException(status_code=500, detail=detail) from error