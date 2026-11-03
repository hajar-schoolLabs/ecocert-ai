from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.enums import StandardStatus


class VersionStandard(Base):
    __tablename__ = "version_standard"

    __table_args__ = (
        UniqueConstraint(
            "standard_id",
            "numero_version",
            name="uq_version_standard_numero",
        ),
        CheckConstraint(
            "numero_version > 0",
            name="ck_version_standard_numero_positif",
        ),
    )

    id = Column(Integer, primary_key=True)

    standard_id = Column(
        Integer,
        ForeignKey("standard.id", ondelete="RESTRICT"),
        nullable=False,
    )

    numero_version = Column(Integer, nullable=False)

    statut = Column(
        Enum(StandardStatus, name="standard_status"),
        nullable=False,
        server_default=StandardStatus.BROUILLON.value,
    )

    reference_document = Column(String(500), nullable=True)

    criteres_extraits = Column(JSONB, nullable=True)
    regles_scoring = Column(JSONB, nullable=True)

    validated_by = Column(
        Integer,
        ForeignKey("utilisateur.id", ondelete="RESTRICT"),
        nullable=True,
    )

    published_at = Column(
        DateTime(timezone=True),
        nullable=True,
    )

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    standard = relationship(
        "Standard",
        back_populates="versions",
    )

    criteres = relationship(
        "Critere",
        back_populates="version_standard",
    )

    documents_requis = relationship(
        "DocumentRequis",
        back_populates="version_standard",
    )

    demandes = relationship(
        "Demande",
        back_populates="version_standard",
    )