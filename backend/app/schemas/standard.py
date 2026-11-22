"""Pydantic schemas for Standard and StandardVersion."""
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import StandardStatus
from app.schemas.criterion import CriterionRead


# ─── Standard ───
class StandardBase(BaseModel):
    name: str = Field(..., max_length=200, description="Label name")
    description: Optional[str] = None
    sector: str = Field(..., max_length=100, description="cement, steel, energy...")


class StandardCreate(StandardBase):
    """Payload to create a Standard (auto-creates first DRAFT version)."""
    pass


class StandardUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=200)
    description: Optional[str] = None
    sector: Optional[str] = Field(None, max_length=100)


class StandardRead(StandardBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_by: int
    created_at: datetime
    versions: List["StandardVersionRead"] = []


# ─── StandardVersion ───
class StandardVersionCreate(BaseModel):
    """Payload to add a new version to an existing Standard."""
    scoring_rules: Optional[dict] = Field(
        None, description="Weights, penalties, recommendation thresholds"
    )


class StandardVersionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    standard_id: int
    version_number: int
    status: StandardStatus
    source_document_key: Optional[str] = None
    extracted_criteria: Optional[dict] = None
    scoring_rules: Optional[dict] = None
    validated_by: Optional[int] = None
    published_at: Optional[datetime] = None
    created_at: datetime


class StandardVersionDetailRead(StandardVersionRead):
    criteria: List[CriterionRead] = Field(default_factory=list)


# Resolve forward refs
StandardRead.model_rebuild()