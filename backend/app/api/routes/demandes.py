"""Certification application endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_factory
from app.models.user import User
from app.schemas.application import ApplicationCreate, ApplicationRead
from app.services import application_service

router = APIRouter()


@router.post("/", response_model=ApplicationRead, status_code=201)
def create_draft(
    payload: ApplicationCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_factory),
):
    """Create a draft for the authenticated factory."""
    return application_service.create_draft(
        db,
        user.id,
        payload.standard_version_id,
    )


@router.get("/")
def list_demandes():
    return []
