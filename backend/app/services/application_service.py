"""Business logic for certification applications."""
from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.application import Application
# from app.models.application_status_history import ApplicationStatusHistory  # unused: a draft writes no history row
from app.models.enums import ApplicationStatus, StandardStatus
from app.models.factory import Factory
from app.models.standard_version import StandardVersion


ACTIVE_APPLICATION_STATUSES = (
    ApplicationStatus.DRAFT,
    ApplicationStatus.PENDING,
    ApplicationStatus.PROCESSING,
    ApplicationStatus.ANALYSIS_COMPLETED,
    ApplicationStatus.ERROR,
    ApplicationStatus.NEEDS_REVISION,
)

ACTIVE_APPLICATION_INDEX = "uq_application_active_factory_version"


def create_draft(
    db: Session,
    user_id: int,
    standard_version_id: int,
) -> Application:
    """Create a draft and its initial status history in one transaction."""
    factory = (
        db.query(Factory)
        .filter(Factory.user_id == user_id)
        .first()
    )
    if not factory:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No factory profile is associated with this user",
        )

    standard_version = (
        db.query(StandardVersion)
        .filter(StandardVersion.id == standard_version_id)
        .first()
    )
    if not standard_version:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Standard version {standard_version_id} not found",
        )
    if standard_version.status != StandardStatus.PUBLISHED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only published standard versions can be used",
        )

    existing_application = (
        db.query(Application)
        .filter(
            Application.factory_id == factory.id,
            Application.standard_version_id == standard_version_id,
            Application.status.in_(ACTIVE_APPLICATION_STATUSES),
        )
        .first()
    )
    if existing_application:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An active application already exists for this factory and version",
        )

    application = Application(
        factory_id=factory.id,
        standard_version_id=standard_version_id,
        status=ApplicationStatus.DRAFT,
        submitted_at=None,
    )

    try:
        db.add(application)
        db.flush()
        # A draft is private to the factory and is not part of the history:
        # the history starts when the request is submitted (None -> PENDING).
        # db.add(
        #     ApplicationStatusHistory(
        #         application_id=application.id,
        #         from_status=None,
        #         to_status=ApplicationStatus.DRAFT,
        #         changed_by=user_id,
        #         reason="Draft created",
        #     )
        # )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if _is_active_application_conflict(exc):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An active application already exists for this factory and version",
            ) from exc
        raise
    except Exception:
        db.rollback()
        raise

    db.refresh(application)
    return application


# list_applications and get_application served only /api/demandes, now unplugged:
# /api/applications uses factory_application_service.list_applications and get_detail.
# def list_applications(
#     db: Session,
#     user_id: int,
#     skip: int = 0,
#     limit: int = 20,
# ) -> list[Application]:
#     """List the authenticated factory's applications, newest first."""
#     factory = (
#         db.query(Factory)
#         .filter(Factory.user_id == user_id)
#         .first()
#     )
#     if not factory:
#         raise HTTPException(
#             status_code=status.HTTP_403_FORBIDDEN,
#             detail="No factory profile is associated with this user",
#         )
#
#     return (
#         db.query(Application)
#         .filter(Application.factory_id == factory.id)
#         .order_by(Application.created_at.desc(), Application.id.desc())
#         .offset(skip)
#         .limit(limit)
#         .all()
#     )
#
#
# def get_application(
#     db: Session,
#     user_id: int,
#     application_id: int,
# ) -> Application:
#     """Get one application belonging to the authenticated factory."""
#     factory = (
#         db.query(Factory)
#         .filter(Factory.user_id == user_id)
#         .first()
#     )
#     if not factory:
#         raise HTTPException(
#             status_code=status.HTTP_403_FORBIDDEN,
#             detail="No factory profile is associated with this user",
#         )
#
#     application = (
#         db.query(Application)
#         .filter(
#             Application.id == application_id,
#             Application.factory_id == factory.id,
#         )
#         .first()
#     )
#     if not application:
#         raise HTTPException(
#             status_code=status.HTTP_404_NOT_FOUND,
#             detail=f"Application {application_id} not found",
#         )
#     return application


def _is_active_application_conflict(error: IntegrityError) -> bool:
    diagnostic = getattr(error.orig, "diag", None)
    return getattr(diagnostic, "constraint_name", None) == ACTIVE_APPLICATION_INDEX
