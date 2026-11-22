#H: Shared FastAPI dependencies
"""FastAPI dependencies: get current user, require roles."""
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.models.enums import UserRole
from app.core.database import get_db
from app.core.security import decode_access_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
):
    """Extract and validate the current user from JWT."""
    from app.models.user import User  # local import to avoid circular

    payload = decode_access_token(token)
    if not payload or "sub" not in payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        user_id = int(payload["sub"])
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token subject",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )
    return user


def require_admin(user=Depends(get_current_user)):
    """Require the current user to be an admin."""
    if user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return user


def require_factory(user=Depends(get_current_user)):
    """Require the current user to be a factory."""
    if user.role != UserRole.FACTORY:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Factory access required",
        )
    return user


def get_current_factory(
    user=Depends(require_factory),
    db: Session = Depends(get_db),
):
    """Return the factory of the current user. Every route uses it to stay on its own data."""
    from app.models.factory import Factory  # local import to avoid circular

    factory = db.query(Factory).filter(Factory.user_id == user.id).first()
    if not factory:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Factory profile not found",
        )
    return factory
