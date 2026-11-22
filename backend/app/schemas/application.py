"""Pydantic schemas for certification applications."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from app.models.enums import ApplicationStatus


class ApplicationCreate(BaseModel):
    standard_version_id: int = Field(..., ge=1)

    class Config:
        extra = "forbid"


class ApplicationRead(BaseModel):
    id: int
    factory_id: int
    standard_version_id: int
    status: ApplicationStatus
    created_at: datetime
    submitted_at: Optional[datetime] = None

    class Config:
        from_attributes = True
