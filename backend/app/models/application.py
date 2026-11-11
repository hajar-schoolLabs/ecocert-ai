from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    func,
    text,
)
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.enums import ApplicationStatus


class Application(Base):
    __tablename__ = "application"

    __table_args__ = (
        CheckConstraint(
            "(status = 'DRAFT') = (submitted_at IS NULL)",
            name="ck_application_submission_state",
        ),
        Index(
            "uq_application_active_factory_version",
            "factory_id",
            "standard_version_id",
            unique=True,
            postgresql_where=text(
                "status IN ("
                "'DRAFT', 'PENDING', 'PROCESSING', "
                "'ANALYSIS_COMPLETED', 'ERROR', 'NEEDS_REVISION'"
                ")"
            ),
        ),
    )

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
        server_default=ApplicationStatus.DRAFT.value,
    )

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    submitted_at = Column(
        DateTime(timezone=True),
        nullable=True,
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

    decisions = relationship(
        "Decision",
        back_populates="application",
        order_by="(Decision.decided_at, Decision.id)",
    )

    status_history = relationship(
        "ApplicationStatusHistory",
        back_populates="application",
        order_by=(
            "(ApplicationStatusHistory.changed_at, "
            "ApplicationStatusHistory.id)"
        ),
    )

    @property
    def latest_decision(self):
        return self.decisions[-1] if self.decisions else None