from sqlalchemy import Column, ForeignKey, Integer
from sqlalchemy.orm import relationship

from app.core.database import Base


class AnalysisDocument(Base):
    __tablename__ = "analysis_document"

    analysis_id = Column(
        Integer,
        ForeignKey("analysis.id", ondelete="RESTRICT"),
        primary_key=True,
    )

    document_id = Column(
        Integer,
        ForeignKey("document.id", ondelete="RESTRICT"),
        primary_key=True,
        index=True,
    )

    analysis = relationship(
        "Analysis",
        back_populates="document_links",
    )

    document = relationship(
        "Document",
        back_populates="analysis_links",
    )