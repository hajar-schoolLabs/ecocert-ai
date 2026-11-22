from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.enums import AnalysisStatus, Recommendation


class Analysis(Base):
    __tablename__ = "analysis"

    __table_args__ = (
        UniqueConstraint(
            "application_id",
            "attempt_number",
            name="uq_analysis_application_attempt",
        ),
        CheckConstraint(
            "attempt_number > 0",
            name="ck_analysis_attempt_positive",
        ),
        CheckConstraint(
            "global_score >= 0 AND global_score <= 100",
            name="ck_analysis_global_score",
        ),
        Index(
            "uq_analysis_active_per_application",
            "application_id",
            unique=True,
            postgresql_where=text(
                "status IN ('PENDING', 'PROCESSING')"
            ),
        ),
    )

    id = Column(Integer, primary_key=True)

    application_id = Column(
        Integer,
        ForeignKey("application.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    attempt_number = Column(Integer, nullable=False)

    triggered_by = Column(
        Integer,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    status = Column(
        Enum(AnalysisStatus, name="analysis_status"),
        nullable=False,
        server_default=AnalysisStatus.PENDING.value,
    )

    started_at = Column(
        DateTime(timezone=True),
        nullable=True,
    )

    finished_at = Column(
        DateTime(timezone=True),
        nullable=True,
    )

    global_score = Column(Numeric(5, 2), nullable=True)

    recommendation = Column(
        Enum(Recommendation, name="recommendation"),
        nullable=True,
    )

    report = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)

    application = relationship(
        "Application",
        back_populates="analyses",
    )

    agent_executions = relationship(
        "AgentExecution",
        back_populates="analysis",
    )

    criterion_results = relationship(
        "CriterionResult",
        back_populates="analysis",
    )

    document_links = relationship(
        "AnalysisDocument",
        back_populates="analysis",
    )

    decision = relationship(
        "Decision",
        back_populates="analysis",
        uselist=False,
    )
