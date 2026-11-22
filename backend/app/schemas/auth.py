"""Pydantic schemas for registration, login and the current user."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.core.security import BCRYPT_MAX_BYTES
from app.models.enums import UserRole
from app.schemas.factory import FactoryCreate, FactoryRead


def _check_password_bytes(value: str) -> str:
    # bcrypt only uses the first 72 bytes, so longer passwords are refused.
    if len(value.encode("utf-8")) > BCRYPT_MAX_BYTES:
        raise ValueError("Password is too long (72 bytes maximum)")
    return value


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
        # # bcrypt only uses the first 72 bytes, so longer passwords are refused.
        # if len(value.encode("utf-8")) > BCRYPT_MAX_BYTES:
        #     raise ValueError("Password is too long (72 bytes maximum)")
        # return value
        return _check_password_bytes(value)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=1)
    password: str = Field(..., min_length=8)

    @field_validator("password")
    @classmethod
    def check_password_length(cls, value: str) -> str:
        return _check_password_bytes(value)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=8)

    @field_validator("current_password", "new_password")
    @classmethod
    def check_password_length(cls, value: str) -> str:
        return _check_password_bytes(value)


class MessageResponse(BaseModel):
    detail: str


class CurrentUser(BaseModel):
    """Public profile returned by /me. password_hash is not a field, so it can never be returned."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    role: UserRole


class UserRead(CurrentUser):
    """Full view of a user, returned after registration."""
    is_active: bool
    created_at: datetime


class RegisterResponse(UserRead):
    factory: FactoryRead


class TokenResponse(BaseModel):
    access_token: str
    token_type: str
