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

    demande_id = Column(
        Integer,
        ForeignKey("demande.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )

    analyse_id = Column(
        Integer,
        ForeignKey("analyse.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )

    decided_by = Column(
        Integer,
        ForeignKey("utilisateur.id", ondelete="RESTRICT"),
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

    demande = relationship(
        "Demande",
        back_populates="decision",
    )

    analyse = relationship(
        "Analyse",
        back_populates="decision",
    )