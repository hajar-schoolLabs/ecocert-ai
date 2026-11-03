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


class ResultatCritere(Base):
    __tablename__ = "resultat_critere"

    __table_args__ = (
        UniqueConstraint(
            "analyse_id",
            "critere_id",
            name="uq_resultat_analyse_critere",
        ),
        CheckConstraint(
            "score_obtenu >= 0 AND score_obtenu <= 100",
            name="ck_resultat_score",
        ),
        CheckConstraint(
            "contribution_score >= 0 "
            "AND contribution_score <= 100",
            name="ck_resultat_contribution",
        ),
    )

    id = Column(Integer, primary_key=True)

    analyse_id = Column(
        Integer,
        ForeignKey("analyse.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    critere_id = Column(
        Integer,
        ForeignKey("critere.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    valeur_declaree = Column(Numeric(18, 6), nullable=True)
    valeur_capteurs = Column(Numeric(18, 6), nullable=True)
    valeur_retenue = Column(Numeric(18, 6), nullable=True)

    etat_conformite = Column(
        Enum(ComplianceStatus, name="compliance_status"),
        nullable=False,
    )

    score_obtenu = Column(Numeric(5, 2), nullable=True)
    contribution_score = Column(Numeric(5, 2), nullable=True)

    justification = Column(Text, nullable=False)
    preuves = Column(JSONB, nullable=True)

    analyse = relationship(
        "Analyse",
        back_populates="resultats_criteres",
    )

    critere = relationship(
        "Critere",
        back_populates="resultats",
    )