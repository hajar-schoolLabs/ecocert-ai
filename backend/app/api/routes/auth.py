"""Authentication endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.security import BCRYPT_MAX_BYTES, create_access_token, verify_password
from app.models.user import User
from app.schemas.auth import (
    ChangePasswordRequest,
    CurrentUser,
    ForgotPasswordRequest,
    MessageResponse,
    RegisterRequest,
    RegisterResponse,
    ResetPasswordRequest,
    TokenResponse,
)
from app.services import auth_service

router = APIRouter()


@router.post("/register", response_model=RegisterResponse, status_code=201)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    """Create a FACTORY user and its factory in one transaction."""
    return auth_service.register_factory(db, payload)


@router.post("/login", response_model=TokenResponse)
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    # bcrypt only reads 72 bytes, so a longer password is refused, as at registration.
    if len(form_data.password.encode("utf-8")) > BCRYPT_MAX_BYTES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Password is too long (72 bytes maximum)",
        )
    email = form_data.username.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive",
        )

    role = user.role.value if hasattr(user.role, "value") else str(user.role)
    access_token = create_access_token(
        {"sub": str(user.id), "role": role}
    )
    return {"access_token": access_token, "token_type": "bearer"}


# @router.get("/me", response_model=UserRead)  # also returned is_active and created_at
@router.get("/me", response_model=CurrentUser)
def me(user: User = Depends(get_current_user)):
    return user


@router.post("/forgot-password", response_model=MessageResponse, status_code=202)
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    """Send a reset link by email. Same answer for every email, known or not."""
    return {"detail": auth_service.request_password_reset(db, payload.email)}


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    """Set a new password with the token from the reset link."""
    return {"detail": auth_service.reset_password(db, payload.token, payload.password)}


@router.post("/change-password", response_model=MessageResponse)
def change_password(
    payload: ChangePasswordRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """The signed-in user (admin or factory) changes their own password."""
    return {"detail": auth_service.change_password(
        db, user, payload.current_password, payload.new_password)}
