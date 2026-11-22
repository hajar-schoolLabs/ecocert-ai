"""Old factory requests API (/api/demandes), kept as comments.

It did the same as /api/applications (app/api/routes/applications.py), which also
edits, submits, cancels, uploads documents and gives the result. Use that one."""

# """Certification application endpoints."""
#
# from typing import List
#
# from fastapi import APIRouter, Depends, Query
# from sqlalchemy.orm import Session
#
# from app.core.database import get_db
# from app.core.dependencies import require_factory
# from app.models.user import User
# from app.schemas.application import ApplicationCreate, ApplicationRead
# from app.services import application_service
#
# router = APIRouter()
#
#
# @router.post("/", response_model=ApplicationRead, status_code=201)
# def create_draft(
#     payload: ApplicationCreate,
#     db: Session = Depends(get_db),
#     user: User = Depends(require_factory),
# ):
#     """Create a draft for the authenticated factory."""
#     return application_service.create_draft(
#         db,
#         user.id,
#         payload.standard_version_id,
#     )
#
#
# @router.get("/")
# def list_demandes(
#     skip: int = Query(0, ge=0),
#     limit: int = Query(20, ge=1, le=100),
#     db: Session = Depends(get_db),
#     user: User = Depends(require_factory),
# ) -> List[ApplicationRead]:
#     """List the authenticated factory's applications."""
#     return application_service.list_applications(
#         db,
#         user.id,
#         skip=skip,
#         limit=limit,
#     )
#
#
# @router.get("/{application_id}", response_model=ApplicationRead)
# def get_demande(
#     application_id: int,
#     db: Session = Depends(get_db),
#     user: User = Depends(require_factory),
# ):
#     """Get one application belonging to the authenticated factory."""
#     return application_service.get_application(
#         db,
#         user.id,
#         application_id,
#     )
