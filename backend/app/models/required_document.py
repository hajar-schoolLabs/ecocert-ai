from sqlalchemy import (
    Boolean,
    Column,
    Enum,
    ForeignKey,
    Integer,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.enums import DocumentType


class RequiredDocument(Base):
    __tablename__ = "required_document"

    __table_args__ = (
        UniqueConstraint(
            "standard_version_id",
            "document_type",
            name="uq_required_document_version_type",
        ),
    )

    id = Column(Integer, primary_key=True)

    standard_version_id = Column(
        Integer,
        ForeignKey("standard_version.id", ondelete="RESTRICT"),
        nullable=False,
    )

    document_type = Column(
        Enum(DocumentType, name="document_type"),
        nullable=False,
    )

    is_required = Column(
        Boolean,
        nullable=False,
        server_default="true",
    )

    standard_version = relationship(
        "StandardVersion",
        back_populates="required_documents",
    )
