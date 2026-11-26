"""Factory API routes: only a signed-in FACTORY reaches them (get_current_factory); every service call checks ownership."""
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Response, UploadFile
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_factory
from app.services import factory_application_service as services
from app.services import notification_service
from app.schemas.factory_application import (
    ApplicationCreate,
    ApplicationDetail,
    ApplicationRead,
    ApplicationSummary,
    ApplicationUpdate,
    DocumentRead,
    HistoryEntry,
    ProgressRead,
    ReasonRequest,
    ResultRead,
    StandardVersionDetail,
)
from app.models.enums import ApplicationStatus, DocumentType
from app.models.factory import Factory

standards_router = APIRouter()
applications_router = APIRouter()


# ─── Standards: this router is included before Hajar's /{standard_id} route ───
@standards_router.get("/published", response_model=List[StandardVersionDetail])
def list_published_standards(
    _factory: Factory = Depends(get_current_factory),
    db: Session = Depends(get_db),
):
    return services.list_published_versions(db)


# ─── Applications ───
@applications_router.get("", response_model=List[ApplicationSummary])
def list_applications(
    status: Optional[ApplicationStatus] = None,
    factory: Factory = Depends(get_current_factory),
    db: Session = Depends(get_db),
):
    return services.list_applications(db, factory, status)


@applications_router.post("", response_model=ApplicationRead, status_code=201)
def create_application(
    payload: ApplicationCreate,
    factory: Factory = Depends(get_current_factory),
    db: Session = Depends(get_db),
):
    return services.create_application(db, factory, payload.standard_version_id)


@applications_router.get("/{application_id}", response_model=ApplicationDetail)
def get_application(
    application_id: int,
    factory: Factory = Depends(get_current_factory),
    db: Session = Depends(get_db),
):
    return services.get_detail(db, factory, application_id)


@applications_router.patch("/{application_id}", response_model=ApplicationRead)
def update_application(
    application_id: int,
    payload: ApplicationUpdate,
    factory: Factory = Depends(get_current_factory),
    db: Session = Depends(get_db),
):
    return services.update_application(db, factory, application_id, payload.standard_version_id)


@applications_router.delete("/{application_id}", status_code=204)
def delete_draft(
    application_id: int,
    factory: Factory = Depends(get_current_factory),
    db: Session = Depends(get_db),
):
    services.delete_draft(db, factory, application_id)
    return Response(status_code=204)


@applications_router.post("/{application_id}/submit", response_model=ApplicationRead)
def submit_application(
    application_id: int,
    background_tasks: BackgroundTasks,
    factory: Factory = Depends(get_current_factory),
    db: Session = Depends(get_db),
):
    result = services.submit_application(db, factory, application_id)
    # Spec §3.2: confirmation to the factory and notification to the admins, sent after the answer
    notification_service.queue_submission_emails(db, application_id, background_tasks)
    return result


@applications_router.post(
    "/{application_id}/cancel",
    response_model=Optional[ApplicationRead],
    responses={204: {"description": "The draft was deleted"}},
)
def cancel_application(
    application_id: int,
    payload: Optional[ReasonRequest] = None,
    factory: Factory = Depends(get_current_factory),
    db: Session = Depends(get_db),
):
    result = services.cancel_application(db, factory, application_id, payload.reason if payload else None)
    return Response(status_code=204) if result is None else result


@applications_router.post("/{application_id}/withdraw", response_model=ApplicationRead)
def withdraw_application(
    application_id: int,
    payload: Optional[ReasonRequest] = None,
    factory: Factory = Depends(get_current_factory),
    db: Session = Depends(get_db),
):
    return services.withdraw_application(db, factory, application_id, payload.reason if payload else None)


# ─── Documents ───
@applications_router.get("/{application_id}/documents", response_model=List[DocumentRead])
def list_documents(
    application_id: int,
    factory: Factory = Depends(get_current_factory),
    db: Session = Depends(get_db),
):
    return services.list_documents(db, factory, application_id)


@applications_router.post("/{application_id}/documents", response_model=DocumentRead, status_code=201)
def upload_document(
    application_id: int,
    document_type: DocumentType = Form(...),
    file: UploadFile = File(...),
    factory: Factory = Depends(get_current_factory),
    db: Session = Depends(get_db),
):
    return services.upload_document(db, factory, application_id, document_type, file)


@applications_router.delete("/{application_id}/documents/{document_id}", status_code=204)
def delete_document(
    application_id: int,
    document_id: int,
    factory: Factory = Depends(get_current_factory),
    db: Session = Depends(get_db),
):
    services.delete_document(db, factory, application_id, document_id)
    return Response(status_code=204)


# ─── Progress and results ───
@applications_router.get("/{application_id}/progress", response_model=ProgressRead)
def get_progress(
    application_id: int,
    factory: Factory = Depends(get_current_factory),
    db: Session = Depends(get_db),
):
    return services.get_progress(db, factory, application_id)


@applications_router.get("/{application_id}/result", response_model=ResultRead)
def get_result(
    application_id: int,
    factory: Factory = Depends(get_current_factory),
    db: Session = Depends(get_db),
):
    return services.get_result(db, factory, application_id)


# ─── History ───
@applications_router.get("/{application_id}/history", response_model=List[HistoryEntry])
def get_history(
    application_id: int,
    factory: Factory = Depends(get_current_factory),
    db: Session = Depends(get_db),
):
    return services.get_history(db, factory, application_id)
