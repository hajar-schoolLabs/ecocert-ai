"""Business logic for factory registration and password reset."""
from urllib.parse import quote

from fastapi import HTTPException, status
from loguru import logger
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.password_reset import (
    RESET_TOKEN_MINUTES,
    create_reset_token,
    password_fingerprint,
    read_reset_token,
)
from app.core.security import hash_password, verify_password
from app.models.enums import UserRole
from app.models.factory import Factory
from app.models.user import User
from app.schemas.auth import RegisterRequest
from app.services.email_service import send_email

EMAIL_TAKEN = "An account with this email already exists"
# Same answer whether the email exists or not, so nobody can test which emails have an account
RESET_REQUESTED = "If an account exists for this email, a reset link has been sent."
RESET_LINK_INVALID = "This reset link is invalid or has expired. Please ask for a new one."
PASSWORD_UPDATED = "Your password has been changed. You can now sign in."
PASSWORD_CHANGED = "Your password has been changed."
WRONG_CURRENT_PASSWORD = "Your current password is incorrect."
SAME_PASSWORD = "The new password must be different from the current one."

ADMIN_PASSWORD_MIN_LENGTH = 12
ADMIN_PASSWORD_RULE = (
    f"An admin password needs at least {ADMIN_PASSWORD_MIN_LENGTH} characters, "
    "with an upper case letter, a lower case letter, a digit and a symbol."
)


def admin_password_problem(password: str) -> str | None:
    """Admins can see every factory's data, so their password must be strong.
    Returns the rule when the password breaks it, None when it is fine."""
    strong = (
        len(password) >= ADMIN_PASSWORD_MIN_LENGTH
        and any(c.isupper() for c in password)
        and any(c.islower() for c in password)
        and any(c.isdigit() for c in password)
        and any(not c.isalnum() and not c.isspace() for c in password)
    )
    return None if strong else ADMIN_PASSWORD_RULE


def _check_role_rules(user: User, password: str) -> None:
    if user.role == UserRole.ADMIN and admin_password_problem(password):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, ADMIN_PASSWORD_RULE)


def register_factory(db: Session, payload: RegisterRequest) -> User:
    """Create the user and its factory together: both are saved, or neither."""
    email = payload.email.lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status.HTTP_409_CONFLICT, EMAIL_TAKEN)

    user = User(
        name=payload.name,
        email=email,
        password_hash=hash_password(payload.password),
        role=UserRole.FACTORY,  # never read from the request
    )
    db.add(user)
    try:
        db.flush()  # gives user.id
        db.add(Factory(user_id=user.id, **payload.factory.model_dump()))
        db.commit()
    except IntegrityError as exc:
        # Two registrations with the same email at the same moment.
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, EMAIL_TAKEN) from exc
    db.refresh(user)
    return user


def request_password_reset(db: Session, email: str) -> str:
    """Email a reset link to an active account. The answer never says if the account exists."""
    user = db.query(User).filter(User.email == email.strip().lower()).first()
    if user is None or not user.is_active:
        logger.info("Password reset asked for an unknown or inactive account")
        return RESET_REQUESTED

    token = create_reset_token(user.id, user.password_hash)
    link = f"{settings.FRONTEND_URL.rstrip('/')}/reset-password?token={quote(token)}"
    send_email(
        user.email,
        "EcoCert AI: reset your password",
        f"Hello {user.name},\n\n"
        f"Someone asked to reset the password of your EcoCert AI account.\n"
        f"To choose a new password, open this link (valid for {RESET_TOKEN_MINUTES} minutes):\n\n"
        f"{link}\n\n"
        f"If you did not ask for this, ignore this email: your password stays the same.\n",
    )
    return RESET_REQUESTED


def reset_password(db: Session, token: str, new_password: str) -> str:
    """Set a new password from a valid reset link. Each link works only once."""
    claims = read_reset_token(token)
    if claims is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, RESET_LINK_INVALID)
    user_id, fingerprint = claims
    user = db.get(User, user_id)
    # A changed password changes the fingerprint: a used or older link is refused
    if (user is None or not user.is_active
            or password_fingerprint(user.password_hash) != fingerprint):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, RESET_LINK_INVALID)
    _check_role_rules(user, new_password)

    user.password_hash = hash_password(new_password)
    db.commit()
    logger.info(f"Password reset for user {user.id}")
    return PASSWORD_UPDATED


def change_password(db: Session, user: User, current_password: str, new_password: str) -> str:
    """A signed-in user (admin or factory) changes their own password.

    The current password is asked again, so someone using an open session
    cannot lock the owner out. Reset links sent before stop working.
    """
    if not verify_password(current_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, WRONG_CURRENT_PASSWORD)
    if current_password == new_password:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, SAME_PASSWORD)
    _check_role_rules(user, new_password)

    user.password_hash = hash_password(new_password)
    db.commit()
    logger.info(f"Password changed by user {user.id}")
    return PASSWORD_CHANGED
