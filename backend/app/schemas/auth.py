"""Pydantic schemas for registration, login and the current user."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.core.security import BCRYPT_MAX_BYTES
from app.models.enums import UserRole
from app.schemas.factory import FactoryCreate, FactoryRead


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=150)
    email: EmailStr
    password: str = Field(..., min_length=8)
    factory: FactoryCreate

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Name cannot be empty")
        return value

    @field_validator("password")
    @classmethod
    def check_password_length(cls, value: str) -> str:
        # bcrypt only uses the first 72 bytes, so longer passwords are refused.
        if len(value.encode("utf-8")) > BCRYPT_MAX_BYTES:
            raise ValueError("Password is too long (72 bytes maximum)")
        return value


class UserRead(BaseModel):
    """Public view of a user. password_hash is not a field, so it can never be returned."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    role: UserRole
    is_active: bool
    created_at: datetime


class RegisterResponse(UserRead):
    factory: FactoryRead


class TokenResponse(BaseModel):
    access_token: str
    token_type: str
