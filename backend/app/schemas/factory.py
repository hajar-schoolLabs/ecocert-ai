"""Pydantic schemas for the factory profile."""
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class FactoryBase(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(..., min_length=1, max_length=200)
    sector: str = Field(..., min_length=1, max_length=100)
    country: str = Field(..., min_length=1, max_length=100)
    address: Optional[str] = None
    technical_contact: Optional[str] = Field(None, max_length=150)
    phone: Optional[str] = Field(None, max_length=30)


class FactoryCreate(FactoryBase):
    """Factory information sent at registration."""


class FactoryUpdate(FactoryBase):
    """Full replacement of the editable profile fields (PUT)."""


class FactoryRead(FactoryBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
