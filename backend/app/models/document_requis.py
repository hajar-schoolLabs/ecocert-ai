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


class DocumentRequis(Base):
    __tablename__ = "document_requis"

    __table_args__ = (
        UniqueConstraint(
            "version_standard_id",
            "type_document",
            name="uq_document_requis_version_type",
        ),
    )

    id = Column(Integer, primary_key=True)

    version_standard_id = Column(
        Integer,
        ForeignKey("version_standard.id", ondelete="RESTRICT"),
        nullable=False,
    )

    type_document = Column(
        Enum(DocumentType, name="document_type"),
        nullable=False,
    )

    obligatoire = Column(
        Boolean,
        nullable=False,
        server_default="true",
    )

    version_standard = relationship(
        "VersionStandard",
        back_populates="documents_requis",
    )