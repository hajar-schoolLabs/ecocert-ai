from sqlalchemy import (
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    func,
)
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.enums import ApplicationStatus


class Demande(Base):
    __tablename__ = "demande"

    id = Column(Integer, primary_key=True)

    usine_id = Column(
        Integer,
        ForeignKey("usine.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    version_standard_id = Column(
        Integer,
        ForeignKey("version_standard.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    statut = Column(
        Enum(ApplicationStatus, name="application_status"),
        nullable=False,
        server_default=ApplicationStatus.EN_ATTENTE.value,
    )

    submitted_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    usine = relationship(
        "Usine",
        back_populates="demandes",
    )

    version_standard = relationship(
        "VersionStandard",
        back_populates="demandes",
    )

    documents = relationship(
        "Document",
        back_populates="demande",
    )

    analyses = relationship(
        "Analyse",
        back_populates="demande",
    )

    decision = relationship(
        "Decision",
        back_populates="demande",
        uselist=False,
    )