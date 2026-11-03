from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    BigInteger,
    String,
    func,
)
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.enums import DocumentType


class Document(Base):
    __tablename__ = "document"

    __table_args__ = (
        CheckConstraint(
            "taille_octets > 0",
            name="ck_document_taille_positive",
        ),
    )

    id = Column(Integer, primary_key=True)

    demande_id = Column(
        Integer,
        ForeignKey("demande.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    type_document = Column(
        Enum(DocumentType, name="document_type"),
        nullable=False,
    )

    nom_original = Column(String(255), nullable=False)
    storage_key = Column(String(500), nullable=False, unique=True)
    mime_type = Column(String(150), nullable=False)

    taille_octets = Column(BigInteger, nullable=False)
    sha256 = Column(String(64), nullable=False)

    uploaded_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    demande = relationship(
        "Demande",
        back_populates="documents",
    )