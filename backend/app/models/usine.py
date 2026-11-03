from sqlalchemy import Column, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.core.database import Base


class Usine(Base):
    __tablename__ = "usine"

    id = Column(Integer, primary_key=True)

    utilisateur_id = Column(
        Integer,
        ForeignKey("utilisateur.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )

    nom = Column(String(200), nullable=False)
    secteur = Column(String(100), nullable=False)
    pays = Column(String(100), nullable=False)

    adresse = Column(Text, nullable=True)
    contact_technique = Column(String(150), nullable=True)
    telephone = Column(String(30), nullable=True)

    utilisateur = relationship(
        "Utilisateur",
        back_populates="usine",
    )

    demandes = relationship(
        "Demande",
        back_populates="usine",
    )