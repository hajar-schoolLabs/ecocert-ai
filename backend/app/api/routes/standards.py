"""HTTP routes for Standards and StandardVersions."""
from typing import List

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_admin, get_current_user
from app.models.user import User
from app.schemas.criterion import CriterionRead, CriterionReplacement
from app.schemas.standard import (
    StandardCreate, StandardRead, StandardUpdate, StandardVersionCreate,
    StandardVersionDetailRead, StandardVersionRead,
)
from app.services import standard_service

router = APIRouter()


# ─── Standards ───
@router.post("/", response_model=StandardRead, status_code=201)
def create_standard(
    name: str = Form(...),
    sector: str = Form(...),
    description: str = Form(None),
    regulation_pdf: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    """Create a new Standard + first DRAFT version (PDF upload)."""
    payload = StandardCreate(name=name, sector=sector, description=description)
    return standard_service.create_standard(db, payload, user.id, regulation_pdf)


@router.get("/", response_model=List[StandardRead])
def list_standards(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return standard_service.list_standards(db, skip, limit)


@router.get("/{standard_id}", response_model=StandardRead)
def get_standard(
    standard_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return standard_service.get_standard(db, standard_id)


@router.get(
    "/{standard_id}/versions/{version_number}",
    response_model=StandardVersionDetailRead,
)
def get_standard_version(
    standard_id: int,
    version_number: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    return standard_service.get_standard_version(db, standard_id, version_number)


@router.get("/{standard_id}/versions/{version_number}/pdf")
def get_standard_version_pdf(
    standard_id: int,
    version_number: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    path = standard_service.get_standard_version_pdf_path(
        db, standard_id, version_number
    )
    return FileResponse(
        path,
        media_type="application/pdf",
        headers={"Content-Disposition": "inline"},
    )


@router.put(
    "/{standard_id}/versions/{version_number}/criteria",
    response_model=List[CriterionRead],
)
def replace_standard_version_criteria(
    standard_id: int,
    version_number: int,
    payload: CriterionReplacement,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    return standard_service.replace_validated_criteria(
        db, standard_id, version_number, payload.criteria
    )


@router.put("/{standard_id}", response_model=StandardRead)
def update_standard(
    standard_id: int,
    payload: StandardUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    return standard_service.update_standard(db, standard_id, payload)


@router.delete("/{standard_id}", status_code=204)
def delete_standard(
    standard_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    standard_service.delete_standard(db, standard_id)
    return None


# ─── StandardVersions ───
@router.post(
    "/{standard_id}/versions",
    response_model=StandardVersionRead,
    status_code=201,
)
def add_version(
    standard_id: int,
    regulation_pdf: UploadFile = File(...),
    scoring_rules: str = Form(None),  # JSON string
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    """Add a new DRAFT version to an existing Standard."""
    import json
    try:
        sr = json.loads(scoring_rules) if scoring_rules else None
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=400,
            detail="scoring_rules must be valid JSON",
        ) from exc
    payload = StandardVersionCreate(scoring_rules=sr)
    return standard_service.add_version(
        db, standard_id, payload, regulation_pdf, user.id
    )


@router.post(
    "/{standard_id}/versions/{version_number}/publish",
    response_model=StandardVersionRead,
)
def publish_version(
    standard_id: int,
    version_number: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    """Transition a version from DRAFT → PUBLISHED."""
    return standard_service.publish_version(
        db, standard_id, version_number, user.id
    )


@router.post(
    "/{standard_id}/versions/{version_number}/close",
    response_model=StandardVersionRead,
)
def close_version(
    standard_id: int,
    version_number: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    """Transition a version from PUBLISHED → CLOSED."""
    return standard_service.close_version(db, standard_id, version_number)