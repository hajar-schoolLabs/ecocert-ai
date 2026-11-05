from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.core.database import Base


class Criterion(Base):
    __tablename__ = "criterion"

    __table_args__ = (
        UniqueConstraint(
            "standard_version_id",
            "code",
            name="uq_criterion_version_code",
        ),
        CheckConstraint(
            "weight >= 0 AND weight <= 100",
            name="ck_criterion_weight",
        ),
        CheckConstraint(
            "operator IN ('<', '<=', '>', '>=', '=')",
            name="ck_criterion_operator",
        ),
    )

    id = Column(Integer, primary_key=True)

    standard_version_id = Column(
        Integer,
        ForeignKey("standard_version.id", ondelete="RESTRICT"),
        nullable=False,
    )

    code = Column(String(100), nullable=False)
    label = Column(String(200), nullable=False)

    operator = Column(String(2), nullable=False)
    threshold_value = Column(Numeric(18, 6), nullable=False)
    unit = Column(String(50), nullable=False)

    comparison_basis = Column(String(150), nullable=False)
    weight = Column(Numeric(5, 2), nullable=False)

    is_blocking = Column(
        Boolean,
        nullable=False,
        server_default="false",
    )

    standard_version = relationship(
        "StandardVersion",
        back_populates="criteria",
    )

    results = relationship(
        "CriterionResult",
        back_populates="criterion",
    )
