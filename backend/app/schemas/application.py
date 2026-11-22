"""Old schemas of /api/demandes, kept as comments.

Use app/schemas/factory_application.py (ApplicationCreate, ApplicationRead...)."""

# """Pydantic schemas for certification applications."""
# from datetime import datetime
# from typing import Optional
#
# from pydantic import BaseModel, ConfigDict, Field
#
# from app.models.enums import ApplicationStatus
#
#
# class ApplicationCreate(BaseModel):
#     model_config = ConfigDict(extra="forbid")
#
#     standard_version_id: int = Field(..., ge=1)
#
#
# class ApplicationRead(BaseModel):
#     model_config = ConfigDict(from_attributes=True)
#
#     id: int
#     factory_id: int
#     standard_version_id: int
#     status: ApplicationStatus
#     created_at: datetime
#     submitted_at: Optional[datetime] = None
