"""Business logic for factory registration."""
from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.enums import UserRole
from app.models.factory import Factory
from app.models.user import User
from app.schemas.auth import RegisterRequest

EMAIL_TAKEN = "An account with this email already exists"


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
