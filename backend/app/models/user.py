from sqlalchemy import (
    Boolean, Column, DateTime, Enum, Integer, String, func
)
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.enums import UserRole


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)

    name = Column(String(150), nullable=False)

    email = Column(
        String(255),
        nullable=False,
        unique=True,
    )

    password_hash = Column(String(255), nullable=False)

    role = Column(
        Enum(UserRole, name="user_role"),
        nullable=False,
    )

    is_active = Column(
        Boolean,
        nullable=False,
        server_default="true",
    )

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    factory = relationship(
        "Factory",
        back_populates="user",
        uselist=False,
    )
