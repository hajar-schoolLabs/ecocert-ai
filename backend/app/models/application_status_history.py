from sqlalchemy import (
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Text,
    func,
)
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.enums import ApplicationStatus


class ApplicationStatusHistory(Base):
    __tablename__ = "application_status_history"

    id = Column(Integer, primary_key=True)

    application_id = Column(
        Integer,
        ForeignKey("application.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    from_status = Column(
        Enum(ApplicationStatus, name="application_status"),
        nullable=True,
    )

    to_status = Column(
        Enum(ApplicationStatus, name="application_status"),
        nullable=False,
    )

    changed_by = Column(
        Integer,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    changed_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    reason = Column(Text, nullable=False)

    application = relationship(
        "Application",
        back_populates="status_history",
    )

    actor = relationship(
        "User",
        foreign_keys=[changed_by],
    )