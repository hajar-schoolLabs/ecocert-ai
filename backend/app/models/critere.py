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


class Critere(Base):
    __tablename__ = "critere"

    __table_args__ = (
        UniqueConstraint(
            "version_standard_id",
            "code",
            name="uq_critere_version_code",
        ),
        CheckConstraint(
            "ponderation >= 0 AND ponderation <= 100",
            name="ck_critere_ponderation",
        ),
        CheckConstraint(
            "operateur IN ('<', '<=', '>', '>=', '=')",
            name="ck_critere_operateur",
        ),
    )

    id = Column(Integer, primary_key=True)

    version_standard_id = Column(
        Integer,
        ForeignKey("version_standard.id", ondelete="RESTRICT"),
        nullable=False,
    )

    code = Column(String(100), nullable=False)
    libelle = Column(String(200), nullable=False)

    operateur = Column(String(2), nullable=False)
    valeur_seuil = Column(Numeric(18, 6), nullable=False)
    unite = Column(String(50), nullable=False)

    base_comparaison = Column(String(150), nullable=False)
    ponderation = Column(Numeric(5, 2), nullable=False)

    est_bloquant = Column(
        Boolean,
        nullable=False,
        server_default="false",
    )

    version_standard = relationship(
        "VersionStandard",
        back_populates="criteres",
    )

    resultats = relationship(
        "ResultatCritere",
        back_populates="critere",
    )