from sqlalchemy import Column, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.core.database import Base


class Factory(Base):
    __tablename__ = "factory"

    id = Column(Integer, primary_key=True)

    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )

    name = Column(String(200), nullable=False)
    sector = Column(String(100), nullable=False)
    country = Column(String(100), nullable=False)

    address = Column(Text, nullable=True)
    technical_contact = Column(String(150), nullable=True)
    phone = Column(String(30), nullable=True)

    user = relationship(
        "User",
        back_populates="factory",
    )

    applications = relationship(
        "Application",
        back_populates="factory",
    )
