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


class StandardVersion(Base):
    __tablename__ = "standard_version"

    __table_args__ = (
        UniqueConstraint(
            "standard_id",
            "version_number",
            name="uq_standard_version_number",
        ),
        CheckConstraint(
            "version_number > 0",
            name="ck_standard_version_number_positive",
        ),
    )

    id = Column(Integer, primary_key=True)

    standard_id = Column(
        Integer,
        ForeignKey("standard.id", ondelete="RESTRICT"),
        nullable=False,
    )

    version_number = Column(Integer, nullable=False)

    status = Column(
        Enum(StandardStatus, name="standard_status"),
        nullable=False,
        server_default=StandardStatus.DRAFT.value,
    )

    source_document_key = Column(String(500), nullable=True)

    extracted_criteria = Column(JSONB, nullable=True)
    scoring_rules = Column(JSONB, nullable=True)

    validated_by = Column(
        Integer,
        ForeignKey("users.id", ondelete="RESTRICT"),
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

    criteria = relationship(
        "Criterion",
        back_populates="standard_version",
    )

    required_documents = relationship(
        "RequiredDocument",
        back_populates="standard_version",
    )

    applications = relationship(
        "Application",
        back_populates="standard_version",
    )
