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


class ExecutionAgent(Base):
    __tablename__ = "execution_agent"

    __table_args__ = (
        UniqueConstraint(
            "analyse_id",
            "agent_code",
            name="uq_execution_agent_analyse_code",
        ),
    )

    id = Column(Integer, primary_key=True)

    analyse_id = Column(
        Integer,
        ForeignKey("analyse.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    agent_code = Column(
        Enum(AgentCode, name="agent_code"),
        nullable=False,
    )

    statut = Column(
        Enum(AgentStatus, name="agent_status"),
        nullable=False,
        server_default=AgentStatus.EN_ATTENTE.value,
    )

    output_json = Column(JSONB, nullable=True)

    modele = Column(String(150), nullable=True)
    prompt_version = Column(String(50), nullable=True)

    started_at = Column(
        DateTime(timezone=True),
        nullable=True,
    )

    finished_at = Column(
        DateTime(timezone=True),
        nullable=True,
    )

    message_erreur = Column(Text, nullable=True)

    analyse = relationship(
        "Analyse",
        back_populates="executions_agents",
    )