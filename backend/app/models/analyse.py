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


class Analyse(Base):
    __tablename__ = "analyse"

    __table_args__ = (
        UniqueConstraint(
            "demande_id",
            "numero_tentative",
            name="uq_analyse_demande_tentative",
        ),
        CheckConstraint(
            "numero_tentative > 0",
            name="ck_analyse_tentative_positive",
        ),
        CheckConstraint(
            "score_global >= 0 AND score_global <= 100",
            name="ck_analyse_score_global",
        ),
        Index(
            "uq_analyse_active_par_demande",
            "demande_id",
            unique=True,
            postgresql_where=text(
                "statut IN ('EN_ATTENTE', 'EN_COURS')"
            ),
        ),
    )

    id = Column(Integer, primary_key=True)

    demande_id = Column(
        Integer,
        ForeignKey("demande.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    numero_tentative = Column(Integer, nullable=False)

    triggered_by = Column(
        Integer,
        ForeignKey("utilisateur.id", ondelete="RESTRICT"),
        nullable=False,
    )

    statut = Column(
        Enum(AnalysisStatus, name="analysis_status"),
        nullable=False,
        server_default=AnalysisStatus.EN_ATTENTE.value,
    )

    started_at = Column(
        DateTime(timezone=True),
        nullable=True,
    )

    finished_at = Column(
        DateTime(timezone=True),
        nullable=True,
    )

    score_global = Column(Numeric(5, 2), nullable=True)

    recommandation = Column(
        Enum(Recommendation, name="recommendation"),
        nullable=True,
    )

    rapport = Column(Text, nullable=True)
    message_erreur = Column(Text, nullable=True)

    demande = relationship(
        "Demande",
        back_populates="analyses",
    )

    executions_agents = relationship(
        "ExecutionAgent",
        back_populates="analyse",
    )

    resultats_criteres = relationship(
        "ResultatCritere",
        back_populates="analyse",
    )

    decision = relationship(
        "Decision",
        back_populates="analyse",
        uselist=False,
    )