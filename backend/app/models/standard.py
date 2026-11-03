from sqlalchemy import (
    Column, DateTime, ForeignKey, Integer, String, Text, func
)
from sqlalchemy.orm import relationship

from app.core.database import Base


class Standard(Base):
    __tablename__ = "standard"

    id = Column(Integer, primary_key=True)

    nom = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    secteur = Column(String(100), nullable=False)

    created_by = Column(
        Integer,
        ForeignKey("utilisateur.id", ondelete="RESTRICT"),
        nullable=False,
    )

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    versions = relationship(
        "VersionStandard",
        back_populates="standard",
    )