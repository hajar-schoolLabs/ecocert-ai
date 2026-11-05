from sqlalchemy import (
    CheckConstraint,
    Column,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.enums import ComplianceStatus


class CriterionResult(Base):
    __tablename__ = "criterion_result"

    __table_args__ = (
        UniqueConstraint(
            "analysis_id",
            "criterion_id",
            name="uq_result_analysis_criterion",
        ),
        CheckConstraint(
            "obtained_score >= 0 AND obtained_score <= 100",
            name="ck_result_score",
        ),
        CheckConstraint(
            "score_contribution >= 0 "
            "AND score_contribution <= 100",
            name="ck_result_contribution",
        ),
    )

    id = Column(Integer, primary_key=True)

    analysis_id = Column(
        Integer,
        ForeignKey("analysis.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    criterion_id = Column(
        Integer,
        ForeignKey("criterion.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    declared_value = Column(Numeric(18, 6), nullable=True)
    sensor_value = Column(Numeric(18, 6), nullable=True)
    retained_value = Column(Numeric(18, 6), nullable=True)

    compliance_status = Column(
        Enum(ComplianceStatus, name="compliance_status"),
        nullable=False,
    )

    obtained_score = Column(Numeric(5, 2), nullable=True)
    score_contribution = Column(Numeric(5, 2), nullable=True)

    justification = Column(Text, nullable=False)
    evidence = Column(JSONB, nullable=True)

    analysis = relationship(
        "Analysis",
        back_populates="criterion_results",
    )

    criterion = relationship(
        "Criterion",
        back_populates="results",
    )
