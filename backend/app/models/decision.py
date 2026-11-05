from sqlalchemy import (
    Column,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Text,
    func,
)
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.enums import DecisionStatus


class Decision(Base):
    __tablename__ = "decision"

    id = Column(Integer, primary_key=True)

    application_id = Column(
        Integer,
        ForeignKey("application.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )

    analysis_id = Column(
        Integer,
        ForeignKey("analysis.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )

    decided_by = Column(
        Integer,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    decision = Column(
        Enum(DecisionStatus, name="decision_status"),
        nullable=False,
    )

    justification = Column(Text, nullable=False)

    decided_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    valid_until = Column(Date, nullable=True)

    application = relationship(
        "Application",
        back_populates="decision",
    )

    analysis = relationship(
        "Analysis",
        back_populates="decision",
    )
