"""business rules of the factory test API.

Rules:
- Every query is filtered by the current factory. Another factory's application
  is answered as 404, so the API does not reveal that it exists.
- Edit and cancel are possible only before the first analysis (409 after).
- Cancelling a DRAFT deletes it. Cancelling a PENDING request sets CANCELLED.
- Every status change, and every edit of a submitted request, adds a row to
  application_status_history.
- A replaced or deleted document is kept and marked superseded, never erased.
"""
import csv
import hashlib
import io
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Tuple

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.models.agent_execution import AgentExecution
from app.models.analysis import Analysis
from app.models.application import Application
from app.models.application_status_history import ApplicationStatusHistory
from app.models.criterion_result import CriterionResult
from app.models.document import Document
from app.models.enums import (
    AgentCode,
    AnalysisStatus,
    ApplicationStatus,
    ComplianceStatus,
    DocumentType,
    StandardStatus,
)
from app.models.factory import Factory
from app.models.required_document import RequiredDocument
from app.models.standard_version import StandardVersion
from app.services.application_service import create_draft
from app.core.storage import resolve_storage_path

LOCKED = "The analysis has already been launched, so this request can no longer be edited or cancelled"
NOT_FOUND = "Application not found"

UPLOAD_STATUSES = (ApplicationStatus.DRAFT, ApplicationStatus.PENDING, ApplicationStatus.NEEDS_REVISION)
SUBMIT_STATUSES = (ApplicationStatus.DRAFT, ApplicationStatus.NEEDS_REVISION)
WITHDRAW_STATUSES = (
    ApplicationStatus.PENDING,  # only after a correction cycle (checked below)
    ApplicationStatus.ERROR,
    ApplicationStatus.ANALYSIS_COMPLETED,
    ApplicationStatus.NEEDS_REVISION,
)
# Statuses where the latest completed analysis may be shown to the factory.
RESULT_STATUSES = (
    ApplicationStatus.ANALYSIS_COMPLETED,
    ApplicationStatus.NEEDS_REVISION,
    ApplicationStatus.CERTIFIED,
    ApplicationStatus.CONDITIONALLY_CERTIFIED,
    ApplicationStatus.REJECTED,
    ApplicationStatus.WITHDRAWN,
)

CHUNK_SIZE = 1024 * 1024
CSV_DELIMITERS = ",;\t"
CSV_ROWS_CHECKED = 20
MAX_FILENAME_LENGTH = 255


# ─── Published standards ───
def with_details():
    """Loading options, so one version does not trigger one query per relation."""
    return (
        selectinload(StandardVersion.standard),
        selectinload(StandardVersion.criteria),
        selectinload(StandardVersion.required_documents),
    )


def list_published_versions(db: Session) -> List[StandardVersion]:
    return (
        db.query(StandardVersion)
        .options(*with_details())
        .filter(StandardVersion.status == StandardStatus.PUBLISHED)
        .order_by(StandardVersion.published_at.desc())
        .all()
    )


def _published_version(db: Session, version_id: int) -> StandardVersion:
    version = (
        db.query(StandardVersion)
        .filter(StandardVersion.id == version_id, StandardVersion.status == StandardStatus.PUBLISHED)
        .first()
    )
    if not version:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This standard version is not published")
    return version


# ─── Helpers ───
def get_own_application(db: Session, factory: Factory, application_id: int, lock: bool = False) -> Application:
    """The application, only if it belongs to this factory. lock=True for changes."""
    query = db.query(Application).filter(
        Application.id == application_id,
        Application.factory_id == factory.id,
    )
    if lock:
        # Waits if the admin is launching an analysis at the same moment.
        query = query.with_for_update()
    application = query.first()
    if not application:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    return application


def has_analysis(db: Session, application_id: int) -> bool:
    return db.query(Analysis.id).filter(Analysis.application_id == application_id).first() is not None


def _read(application: Application, analysed: bool) -> dict:
    return {
        "id": application.id,
        "factory_id": application.factory_id,
        "standard_version_id": application.standard_version_id,
        "status": application.status,
        "created_at": application.created_at,
        "submitted_at": application.submitted_at,
        "updated_at": application.updated_at,
        "has_analysis": analysed,
    }


def _record(db: Session, application: Application, to_status: ApplicationStatus, user_id: int, reason: str) -> None:
    """Change the status (or keep it) and write the history row in the same transaction."""
    db.add(ApplicationStatusHistory(
        application_id=application.id,
        # from_status=application.status,
        # A draft is not part of the history: a first submission is written None -> PENDING.
        from_status=None if application.status == ApplicationStatus.DRAFT else application.status,
        to_status=to_status,
        changed_by=user_id,
        reason=reason,
    ))
    application.status = to_status


def _active_documents(db: Session, application_id: int) -> List[Document]:
    return (
        db.query(Document)
        .filter(Document.application_id == application_id, Document.superseded_at.is_(None))
        .order_by(Document.document_type)
        .all()
    )


def _missing_documents(db: Session, application: Application) -> List[DocumentType]:
    required = (
        db.query(RequiredDocument.document_type)
        .filter(
            RequiredDocument.standard_version_id == application.standard_version_id,
            RequiredDocument.is_required.is_(True),
        )
        .all()
    )
    uploaded = {row.document_type for row in _active_documents(db, application.id)}
    return [row.document_type for row in required if row.document_type not in uploaded]


# ─── Applications ───
def list_applications(db: Session, factory: Factory, application_status: Optional[ApplicationStatus]) -> List[dict]:
    query = (
        db.query(Application)
        .options(selectinload(Application.standard_version).selectinload(StandardVersion.standard))
        .filter(Application.factory_id == factory.id)
    )
    if application_status:
        query = query.filter(Application.status == application_status)
    applications = query.order_by(Application.created_at.desc(), Application.id.desc()).all()

    analysed = {
        row.application_id
        for row in db.query(Analysis.application_id)
        .filter(Analysis.application_id.in_([app.id for app in applications]))
        .distinct()
    }
    return [
        {
            **_read(app, app.id in analysed),
            "standard_name": app.standard_version.standard.name,
            "version_number": app.standard_version.version_number,
        }
        for app in applications
    ]


def create_application(db: Session, factory: Factory, version_id: int) -> dict:
    # Chaimaa's service (dev) creates the DRAFT and its first history row.
    application = create_draft(db, factory.user_id, version_id)
    return _read(application, False)


def get_detail(db: Session, factory: Factory, application_id: int) -> dict:
    application = (
        db.query(Application)
        .options(selectinload(Application.standard_version).options(*with_details()))
        .filter(Application.id == application_id, Application.factory_id == factory.id)
        .first()
    )
    if not application:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    return {
        **_read(application, has_analysis(db, application.id)),
        "standard_version": application.standard_version,
        "documents": _active_documents(db, application.id),
    }


def _check_editable(db: Session, application: Application) -> None:
    """Edit and cancel: DRAFT or PENDING, and never after the first analysis."""
    if has_analysis(db, application.id) or application.status not in (
        ApplicationStatus.DRAFT, ApplicationStatus.PENDING,
    ):
        raise HTTPException(status.HTTP_409_CONFLICT, LOCKED)


def update_application(db: Session, factory: Factory, application_id: int, version_id: int) -> dict:
    application = get_own_application(db, factory, application_id, lock=True)
    _check_editable(db, application)
    if application.standard_version_id == version_id:
        return _read(application, False)

    new_version = _published_version(db, version_id)
    old_version = application.standard_version
    reason = (
        f"Standard changed by the factory: {old_version.standard.name} v{old_version.version_number}"
        f" -> {new_version.standard.name} v{new_version.version_number}"
    )
    # A draft is not registered yet, so its edits are not kept. Edits after submission are.
    if application.status != ApplicationStatus.DRAFT:
        _record(db, application, application.status, factory.user_id, reason)
    application.standard_version_id = version_id
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "You already have an active request for this standard version",
        ) from exc
    db.refresh(application)
    return _read(application, False)


def submit_application(db: Session, factory: Factory, application_id: int) -> dict:
    application = get_own_application(db, factory, application_id, lock=True)
    if application.status not in SUBMIT_STATUSES:
        raise HTTPException(status.HTTP_409_CONFLICT, "This request cannot be submitted in its current status")
    missing = _missing_documents(db, application)
    if missing:
        names = ", ".join(item.value for item in missing)
        raise HTTPException(status.HTTP_409_CONFLICT, f"Missing required documents: {names}")

    resubmitted = application.status == ApplicationStatus.NEEDS_REVISION
    _record(
        db, application, ApplicationStatus.PENDING, factory.user_id,
        "Submitted again after corrections" if resubmitted else "Submitted by the factory",
    )
    if application.submitted_at is None:
        application.submitted_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(application)
    return _read(application, has_analysis(db, application.id))


def delete_draft(db: Session, factory: Factory, application_id: int) -> None:
    application = get_own_application(db, factory, application_id, lock=True)
    if application.status != ApplicationStatus.DRAFT:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only a draft can be deleted")
    _delete(db, application)


def _delete(db: Session, application: Application) -> None:
    """A draft is not kept: its documents, files and history go with it."""
    documents = db.query(Document).filter(Document.application_id == application.id).all()
    keys = [row.storage_key for row in documents]
    for row in documents:
        db.delete(row)
    db.query(ApplicationStatusHistory).filter(
        ApplicationStatusHistory.application_id == application.id,
    ).delete(synchronize_session=False)
    db.delete(application)
    db.commit()
    for key in keys:
        _remove_file(key)


def cancel_application(db: Session, factory: Factory, application_id: int, reason: Optional[str]) -> Optional[dict]:
    """DRAFT: deleted (returns None). PENDING before any analysis: CANCELLED."""
    application = get_own_application(db, factory, application_id, lock=True)
    _check_editable(db, application)
    if application.status == ApplicationStatus.DRAFT:
        _delete(db, application)
        return None
    _record(db, application, ApplicationStatus.CANCELLED, factory.user_id, reason or "Cancelled by the factory")
    db.commit()
    db.refresh(application)
    return _read(application, False)


def withdraw_application(db: Session, factory: Factory, application_id: int, reason: Optional[str]) -> dict:
    application = get_own_application(db, factory, application_id, lock=True)
    analysed = has_analysis(db, application.id)
    allowed = application.status in WITHDRAW_STATUSES and (
        application.status != ApplicationStatus.PENDING or analysed
    )
    if not allowed:
        raise HTTPException(status.HTTP_409_CONFLICT, "This request cannot be withdrawn in its current status")
    _record(db, application, ApplicationStatus.WITHDRAWN, factory.user_id, reason or "Withdrawn by the factory")
    db.commit()
    db.refresh(application)
    return _read(application, analysed)


# ─── Documents ───
def list_documents(db: Session, factory: Factory, application_id: int) -> List[Document]:
    application = get_own_application(db, factory, application_id)
    return _active_documents(db, application.id)


def _read_limited(file: UploadFile) -> bytes:
    """Read in chunks and stop as soon as the file passes the size limit."""
    max_bytes = settings.MAX_FILE_SIZE_MB * 1024 * 1024
    chunks, total = [], 0
    while chunk := file.file.read(CHUNK_SIZE):
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                f"File too large (max {settings.MAX_FILE_SIZE_MB} MB)",
            )
        chunks.append(chunk)
    content = b"".join(chunks)
    if not content:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "This file is empty")
    return content


def _is_csv(content: bytes) -> bool:
    """A CSV is readable text whose rows share at least two columns."""
    if b"\x00" in content:
        return False
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return False
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return False
    delimiter = max(CSV_DELIMITERS, key=lines[0].count)
    rows = list(csv.reader(io.StringIO("\n".join(lines[:CSV_ROWS_CHECKED])), delimiter=delimiter))
    return len(rows[0]) >= 2 and all(len(row) == len(rows[0]) for row in rows)


def _detect_type(filename: str, content: bytes) -> Tuple[str, str]:
    """Check the real content, not only the name. Returns (extension, mime type). 422 if wrong."""
    extension = Path(filename).suffix.lower().lstrip(".")
    allowed = [item.strip() for item in settings.ALLOWED_EXTENSIONS.split(",")]
    if extension not in allowed:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"Only {', '.join(item.upper() for item in allowed)} files are accepted",
        )
    if extension == "pdf" and content.startswith(b"%PDF-"):
        return extension, "application/pdf"
    if extension == "csv" and _is_csv(content):
        return extension, "text/csv"
    raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"This file is not a valid {extension.upper()} file")


# Old copy, kept for reference (now app/core/storage.resolve_storage_path):
# def _storage_path(storage_key: str) -> Path:
#     return Path(settings.UPLOAD_DIR) / storage_key


def _storage_path(storage_key: str) -> Path:
    """Path of a stored file: the shared, strictest check of the backend."""
    return resolve_storage_path(storage_key)


def _remove_file(storage_key: str) -> None:
    path = _storage_path(storage_key)
    if path.exists():
        path.unlink()


def _check_can_change_documents(application: Application) -> None:
    if application.status not in UPLOAD_STATUSES:
        raise HTTPException(status.HTTP_409_CONFLICT, "Documents can no longer be changed for this request")


def upload_document(
    db: Session, factory: Factory, application_id: int, document_type: DocumentType, file: UploadFile,
) -> Document:
    """Validate and store a file. A previous file of the same type is kept, marked superseded."""
    application = get_own_application(db, factory, application_id, lock=True)
    _check_can_change_documents(application)
    is_listed = (
        db.query(RequiredDocument.id)
        .filter(
            RequiredDocument.standard_version_id == application.standard_version_id,
            RequiredDocument.document_type == document_type,
        )
        .first()
    )
    if not is_listed:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "This document type is not requested by this standard")

    # basename removes any folder a browser or attacker placed in the name.
    filename = os.path.basename((file.filename or "").replace("\\", "/"))
    content = _read_limited(file)
    extension, mime_type = _detect_type(filename, content)
    # Agent 3 reads the sensor logs as a table: a PDF there made the analysis fail
    # ("'utf-8' codec can't decode byte ...").
    if document_type == DocumentType.SENSORS and extension != "csv":
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Sensor logs must be a CSV file (one row per day: date, NOx, SO2, PM...)",
        )

    # The stored name is generated, so the user's file name never reaches the disk.
    storage_key = f"applications/{application.id}/{document_type.value}/{uuid.uuid4().hex}.{extension}"
    path = _storage_path(storage_key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)

    now = datetime.now(timezone.utc)
    document = Document(
        application_id=application.id,
        document_type=document_type,
        original_filename=filename[-MAX_FILENAME_LENGTH:],
        storage_key=storage_key,
        mime_type=mime_type,
        size_bytes=len(content),
        sha256=hashlib.sha256(content).hexdigest(),
    )
    try:
        (
            db.query(Document)
            .filter(
                Document.application_id == application.id,
                Document.document_type == document_type,
                Document.superseded_at.is_(None),
            )
            .update({Document.superseded_at: now}, synchronize_session=False)
        )
        db.add(document)
        db.commit()
    except Exception:
        db.rollback()
        _remove_file(storage_key)
        raise
    db.refresh(document)
    return document


def delete_document(db: Session, factory: Factory, application_id: int, document_id: int) -> None:
    """Removes the file from the request. The row and the file stay, marked superseded."""
    application = get_own_application(db, factory, application_id, lock=True)
    _check_can_change_documents(application)
    document = (
        db.query(Document)
        .filter(
            Document.id == document_id,
            Document.application_id == application.id,
            Document.superseded_at.is_(None),
        )
        .first()
    )
    if not document:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    document.superseded_at = datetime.now(timezone.utc)
    db.commit()


# ─── Progress and results ───
def _latest_analysis(db: Session, application_id: int) -> Optional[Analysis]:
    return (
        db.query(Analysis)
        .options(selectinload(Analysis.agent_executions))
        .filter(Analysis.application_id == application_id)
        .order_by(Analysis.attempt_number.desc())
        .first()
    )


def get_progress(db: Session, factory: Factory, application_id: int) -> dict:
    application = get_own_application(db, factory, application_id)
    analysis = _latest_analysis(db, application.id)
    return {
        "application_status": application.status,
        "attempt_number": analysis.attempt_number if analysis else None,
        "analysis_status": analysis.status if analysis else None,
        "agents": analysis.agent_executions if analysis else [],
    }


def get_result(db: Session, factory: Factory, application_id: int) -> dict:
    """Factory view of the latest completed analysis. Never the report or measured values."""
    application = get_own_application(db, factory, application_id)
    analysis = (
        db.query(Analysis)
        .filter(Analysis.application_id == application.id, Analysis.status == AnalysisStatus.COMPLETED)
        .order_by(Analysis.attempt_number.desc())
        .first()
    )
    if application.status not in RESULT_STATUSES or not analysis:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No result is available yet")

    results = (
        db.query(CriterionResult)
        .options(selectinload(CriterionResult.criterion))
        .filter(CriterionResult.analysis_id == analysis.id)
        .order_by(CriterionResult.criterion_id)
        .all()
    )
    # Only the decision taken on this analysis.
    decision = next((row for row in application.decisions if row.analysis_id == analysis.id), None)
    return {
        "application_id": application.id,
        "analysis_id": analysis.id,
        "finished_at": analysis.finished_at,
        "global_score": analysis.global_score,
        "recommendation": analysis.recommendation,
        "compliant_count": sum(row.compliance_status == ComplianceStatus.COMPLIANT for row in results),
        "non_compliant_count": sum(row.compliance_status == ComplianceStatus.NON_COMPLIANT for row in results),
        "criteria": [
            {
                "criterion_id": row.criterion_id,
                "code": row.criterion.code,
                "label": row.criterion.label,
                "operator": row.criterion.operator,
                "threshold_value": row.criterion.threshold_value,
                "unit": row.criterion.unit,
                "is_blocking": row.criterion.is_blocking,
                "compliance_status": row.compliance_status,
                "retained_value": float(row.retained_value) if row.retained_value is not None else None,
            }
            for row in results
        ],
        "decision": decision,
        "score_breakdown": _score_breakdown(db, analysis.id),
    }


def _score_breakdown(db: Session, analysis_id: int) -> dict:
    """Points per part of the score, from the Agent 4 output (no measured value in it)."""
    execution = (
        db.query(AgentExecution)
        .filter(AgentExecution.analysis_id == analysis_id, AgentExecution.agent_code == AgentCode.SCORING)
        .first()
    )
    output = execution.output_json if execution is not None else None
    breakdown = output.get("score_breakdown") if isinstance(output, dict) else None
    if not isinstance(breakdown, dict):
        return {}
    return {key: float(value) for key, value in breakdown.items() if isinstance(value, (int, float))}


# ─── History ───
def get_history(db: Session, factory: Factory, application_id: int) -> List[dict]:
    """Status changes and edits, oldest first, from Chaimaa's application_status_history."""
    application = get_own_application(db, factory, application_id)
    rows = (
        db.query(ApplicationStatusHistory)
        .filter(ApplicationStatusHistory.application_id == application.id)
        .order_by(ApplicationStatusHistory.changed_at, ApplicationStatusHistory.id)
        .all()
    )
    # return [
    #     {
    #         "from_status": row.from_status,
    #         "to_status": row.to_status,
    #         "changed_at": row.changed_at,
    #         "reason": row.reason,
    #         "by_you": row.changed_by == factory.user_id,
    #     }
    #     for row in rows
    # ]
    # A draft is not part of the history: older rows that mention it are hidden
    # (None -> DRAFT) or shown as the first submission (DRAFT -> PENDING becomes None -> PENDING).
    return [
        {
            "from_status": None if row.from_status == ApplicationStatus.DRAFT else row.from_status,
            "to_status": row.to_status,
            "changed_at": row.changed_at,
            "reason": row.reason,
            "by_you": row.changed_by == factory.user_id,
        }
        for row in rows
        if row.to_status != ApplicationStatus.DRAFT
    ]
