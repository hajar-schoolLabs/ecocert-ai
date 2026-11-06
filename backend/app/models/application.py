from sqlalchemy import (
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    func,
)
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.enums import ApplicationStatus


class Application(Base):
    __tablename__ = "application"

    id = Column(Integer, primary_key=True)

    factory_id = Column(
        Integer,
        ForeignKey("factory.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    standard_version_id = Column(
        Integer,
        ForeignKey("standard_version.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    status = Column(
        Enum(ApplicationStatus, name="application_status"),
        nullable=False,
        server_default=ApplicationStatus.PENDING.value,
    )

    submitted_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    factory = relationship(
        "Factory",
        back_populates="applications",
    )

    standard_version = relationship(
        "StandardVersion",
        back_populates="applications",
    )

    documents = relationship(
        "Document",
        back_populates="application",
    )

    analyses = relationship(
        "Analysis",
        back_populates="application",
    )

    decision = relationship(
        "Decision",
        back_populates="application",
        uselist=False,
    )
