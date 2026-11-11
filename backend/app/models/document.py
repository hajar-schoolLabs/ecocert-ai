from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    func,
    text,
)
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.enums import DocumentType


class Document(Base):
    __tablename__ = "document"

    __table_args__ = (
        CheckConstraint(
            "size_bytes > 0",
            name="ck_document_size_positive",
        ),
        Index(
            "uq_document_active_application_type",
            "application_id",
            "document_type",
            unique=True,
            postgresql_where=text("superseded_at IS NULL"),
        ),
    )

    id = Column(Integer, primary_key=True)

    application_id = Column(
        Integer,
        ForeignKey("application.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    document_type = Column(
        Enum(DocumentType, name="document_type"),
        nullable=False,
    )

    original_filename = Column(String(255), nullable=False)
    storage_key = Column(String(500), nullable=False, unique=True)
    mime_type = Column(String(150), nullable=False)

    size_bytes = Column(BigInteger, nullable=False)
    sha256 = Column(String(64), nullable=False)

    uploaded_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    superseded_at = Column(
        DateTime(timezone=True),
        nullable=True,
    )

    requested_by_decision_id = Column(
        Integer,
        ForeignKey("decision.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )

    application = relationship(
        "Application",
        back_populates="documents",
    )

    requested_by_decision = relationship(
        "Decision",
        foreign_keys=[requested_by_decision_id],
    )

    analysis_links = relationship(
        "AnalysisDocument",
        back_populates="document",
    )