"""Profile of the current factory."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_factory
from app.models.factory import Factory
from app.schemas.factory import FactoryRead, FactoryUpdate

router = APIRouter()


@router.get("/me", response_model=FactoryRead)
def get_my_factory(factory: Factory = Depends(get_current_factory)):
    return factory


@router.put("/me", response_model=FactoryRead)
def update_my_factory(
    payload: FactoryUpdate,
    factory: Factory = Depends(get_current_factory),
    db: Session = Depends(get_db),
):
    for field, value in payload.model_dump().items():
        setattr(factory, field, value)
    db.commit()
    db.refresh(factory)
    return factory
