"""Sequential orchestration for Agents 2 through 5."""
from datetime import date, datetime, timezone
from typing import Any

from loguru import logger
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.agent_execution import AgentExecution
from app.models.analysis import Analysis
from app.models.analysis_document import AnalysisDocument
from app.models.application import Application
from app.models.document import Document
from app.models.enums import (
    AgentCode,
    AgentStatus,
    AnalysisStatus,
    ApplicationStatus,
)
# from app.services.agent_2_service import execute_agent_2
# execute_agent_2 does not exist (ImportError: the backend could not start).
from app.services.agent_2_service import execute_agent_2_for_analysis
from app.services.agent_3_service import execute_agent_3_for_analysis
from app.services.agent_4_service import execute_agent_4
from app.services.agent_5_service import execute_agent_5_for_analysis


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _build_crewai_plan() -> dict:
    """Build a CrewAI-compatible execution plan when CrewAI is available."""
    try:
        from crewai import Agent, Crew, Process, Task  # noqa: F401
        coordinator = "crewai"
    except ImportError:
        coordinator = "fallback-sequential"

    return {
        "coordinator": coordinator,
        "tasks": [
            {"agent": "Agent 2", "code": "EMISSION"},
            {"agent": "Agent 3", "code": "VERIFICATION"},
            {"agent": "Agent 4", "code": "SCORING"},
            {"agent": "Agent 5", "code": "REPORT"},
        ],
    }


async def run_application_pipeline(
    db: Session,
    application_id: int,
    triggered_by: int,
    evaluation_date: date | None = None,
) -> dict:
    """Run the complete certification pipeline for one submitted application."""
    application = db.get(Application, application_id)
    if application is None:
        raise ValueError(f"Application {application_id} not found")
    if application.status not in (
        ApplicationStatus.PENDING,
        ApplicationStatus.NEEDS_REVISION,
        ApplicationStatus.ERROR,
    ):
        raise ValueError(
            f"Application {application_id} cannot be analyzed from status {application.status.value}"
        )

    latest_attempt = (
        db.query(Analysis.attempt_number)
        .filter(Analysis.application_id == application_id)
        .order_by(Analysis.attempt_number.desc())
        .first()
    )
    attempt_number = (latest_attempt[0] + 1) if latest_attempt else 1

    analysis = Analysis(
        application_id=application.id,
        attempt_number=attempt_number,
        triggered_by=triggered_by,
        status=AnalysisStatus.PROCESSING,
        started_at=_now(),
    )
    db.add(analysis)
    db.flush()

    active_documents = (
        db.query(Document)
        .filter(
            Document.application_id == application.id,
            Document.superseded_at.is_(None),
        )
        .all()
    )
    for document in active_documents:
        db.add(
            AnalysisDocument(
                analysis_id=analysis.id,
                document_id=document.id,
            )
        )

    application.status = ApplicationStatus.PROCESSING
    db.commit()

    plan = _build_crewai_plan()
    logger.info(
        "Starting pipeline for application %s with coordinator %s",
        application_id,
        plan["coordinator"],
    )

    try:
        # agent_2_output = execute_agent_2(db, analysis.id)
        # Agent 2 returns an EmissionReport; Agents 3 and 5 and the response use a dict.
        agent_2_output = execute_agent_2_for_analysis(db, analysis.id).model_dump(mode="json")

        agent_3_output = execute_agent_3_for_analysis(
            db,
            analysis.id,
            agent_2_output,
            evaluation_date=evaluation_date or date.today(),
        )

        agent_4_output = execute_agent_4(db, analysis.id)
        agent_4_dict = agent_4_output.model_dump(mode="json")

        agent_1_output = (
            application.standard_version.extracted_criteria
            if application.standard_version
            else None
        )
        if not agent_1_output:
            raise ValueError("Standard version has no extracted criteria (Agent 1)")

        agent_5_output = await execute_agent_5_for_analysis(
            db,
            analysis.id,
            agent_1_output,
            agent_2_output,
            agent_3_output.model_dump(mode="json"),
            agent_4_dict,
        )

        analysis.status = AnalysisStatus.COMPLETED
        analysis.finished_at = _now()
        analysis.error_message = None
        application.status = ApplicationStatus.ANALYSIS_COMPLETED
        db.commit()

        return {
            "status": "success",
            "coordinator": plan["coordinator"],
            "application_id": application_id,
            "analysis_id": analysis.id,
            "attempt_number": attempt_number,
            "agent_1_output": agent_1_output,
            "agent_2_output": agent_2_output,
            "agent_3_output": agent_3_output.model_dump(mode="json"),
            "agent_4_output": agent_4_dict,
            "agent_5_output": agent_5_output,
        }
    except Exception as exc:
        db.rollback()

        analysis = db.get(Analysis, analysis.id)
        application = db.get(Application, application_id)
        if analysis is not None:
            analysis.status = AnalysisStatus.ERROR
            analysis.finished_at = _now()
            analysis.error_message = str(exc)
        if application is not None:
            application.status = ApplicationStatus.ERROR
        db.commit()
        logger.exception("Pipeline failed for application %s", application_id)
        raise
