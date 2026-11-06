from sqlalchemy import (
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.enums import AgentCode, AgentStatus


class AgentExecution(Base):
    __tablename__ = "agent_execution"

    __table_args__ = (
        UniqueConstraint(
            "analysis_id",
            "agent_code",
            name="uq_agent_execution_analysis_code",
        ),
    )

    id = Column(Integer, primary_key=True)

    analysis_id = Column(
        Integer,
        ForeignKey("analysis.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    agent_code = Column(
        Enum(AgentCode, name="agent_code"),
        nullable=False,
    )

    status = Column(
        Enum(AgentStatus, name="agent_status"),
        nullable=False,
        server_default=AgentStatus.PENDING.value,
    )

    output_json = Column(JSONB, nullable=True)

    model = Column(String(150), nullable=True)
    prompt_version = Column(String(50), nullable=True)

    started_at = Column(
        DateTime(timezone=True),
        nullable=True,
    )

    finished_at = Column(
        DateTime(timezone=True),
        nullable=True,
    )

    error_message = Column(Text, nullable=True)

    analysis = relationship(
        "Analysis",
        back_populates="agent_executions",
    )
