"""Sequential orchestration for Agents 2 through 5."""
import asyncio
from datetime import date, datetime, timezone
from pathlib import Path
# from typing import Any  # unused

from loguru import logger
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.agent_execution import AgentExecution
from app.models.analysis import Analysis
from app.models.analysis_document import AnalysisDocument
from app.models.application import Application
from app.models.application_status_history import ApplicationStatusHistory
from app.models.document import Document
from app.models.enums import (
    AgentCode,
    AgentStatus,
    AnalysisStatus,
    ApplicationStatus,
    DocumentType,
)
from app.services import notification_service
from app.services.sensor_columns import detect_sensor_columns, read_csv_headers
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
    # The pipeline is split in 2 steps so the Celery worker can run the agents
    # in its own process (app/workers/tasks.py):
    #   1. start_application_analysis: checks, new analysis, status PROCESSING
    #   2. run_analysis_agents: Agents 2 -> 3 -> 4 -> 5 on that analysis
    # Without the worker, both steps run here one after the other (same result).
    analysis = start_application_analysis(db, application_id, triggered_by)
    return await run_analysis_agents(db, analysis.id, triggered_by, evaluation_date)


def start_application_analysis(
    db: Session,
    application_id: int,
    triggered_by: int,
) -> Analysis:
    """Create the next analysis attempt and set the application to PROCESSING."""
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

    # Checked before anything runs: without Agent 1 criteria, Agent 4 failed only
    # after Agents 2 and 3 had run (about 5 minutes with mistral on CPU).
    version = application.standard_version
    if version is None or not version.extracted_criteria:
        standard = version.standard.name if version is not None and version.standard else "the standard"
        raise ValueError(
            f"{standard} (version {version.version_number if version else '?'}) has no criteria "
            "extracted by Agent 1. Open the standard version, run the extraction, then launch "
            "the analysis again."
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

    # application.status = ApplicationStatus.PROCESSING
    # db.commit()
    _change_status(db, application, ApplicationStatus.PROCESSING, triggered_by,
                   f"Analysis {attempt_number} started")
    db.commit()
    return analysis


async def run_analysis_agents(
    db: Session,
    analysis_id: int,
    triggered_by: int,
    evaluation_date: date | None = None,
) -> dict:
    """Run Agents 2 to 5 on an analysis created by start_application_analysis."""
    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        raise ValueError(f"Analysis {analysis_id} not found")
    application = analysis.application
    application_id = application.id
    attempt_number = analysis.attempt_number

    plan = _build_crewai_plan()
    # logger.info(
    #     "Starting pipeline for application %s with coordinator %s",
    #     application_id,
    #     plan["coordinator"],
    # )
    # loguru formats with {} (not %s)
    logger.info(
        "Starting pipeline for application {} with coordinator {}",
        application_id,
        plan["coordinator"],
    )

    try:
        # agent_2_output = execute_agent_2(db, analysis.id)
        # Agent 2 returns an EmissionReport; Agents 3 and 5 and the response use a dict.
        # agent_2_output = execute_agent_2_for_analysis(db, analysis.id).model_dump(mode="json")
        # Agents 2, 3 and 4 are synchronous (PDF reading, Ollama): they run in a thread
        # so the server can answer other requests meanwhile.
        await asyncio.to_thread(execute_agent_2_for_analysis, db, analysis.id)
        # The stored output (Agent 2 contract, with "file" and "kind") is what
        # Agents 3, 4 and 5 read.
        agent_2_output = _completed_output(db, analysis.id, AgentCode.EMISSION)

        # agent_3_output = execute_agent_3_for_analysis(
        #     db,
        #     analysis.id,
        #     agent_2_output,
        #     evaluation_date=evaluation_date or date.today(),
        # )
        # Without the CSV columns, Agent 3 skipped the sensor comparison.
        date_column, sensor_columns = _sensor_settings(analysis)
        agent_3_output = await asyncio.to_thread(
            execute_agent_3_for_analysis,
            db,
            analysis.id,
            agent_2_output,
            evaluation_date=evaluation_date or date.today(),
            sensor_date_column=date_column,
            sensor_columns=sensor_columns,
        )

        # agent_4_output = execute_agent_4(db, analysis.id)
        agent_4_output = await asyncio.to_thread(execute_agent_4, db, analysis.id)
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
        # application.status = ApplicationStatus.ANALYSIS_COMPLETED
        _change_status(db, application, ApplicationStatus.ANALYSIS_COMPLETED, triggered_by,
                       f"Analysis {attempt_number} completed")
        db.commit()
        notification_service.notify_analysis_finished(db, analysis.id)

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
            # application.status = ApplicationStatus.ERROR
            _change_status(db, application, ApplicationStatus.ERROR, triggered_by,
                           f"Analysis {attempt_number} failed: {exc}"[:1000])
        db.commit()
        if analysis is not None:
            notification_service.notify_analysis_finished(db, analysis.id)
        # logger.exception("Pipeline failed for application %s", application_id)
        logger.exception("Pipeline failed for application {}", application_id)
        raise


def _change_status(
    db: Session,
    application: Application,
    to_status: ApplicationStatus,
    changed_by: int,
    reason: str,
) -> None:
    """Change the request status and write the change in application_status_history."""
    db.add(
        ApplicationStatusHistory(
            application_id=application.id,
            from_status=application.status,
            to_status=to_status,
            changed_by=changed_by,
            reason=reason,
        )
    )
    application.status = to_status


def _completed_output(db: Session, analysis_id: int, code: AgentCode) -> dict:
    """The output_json saved by an agent that has COMPLETED."""
    execution = (
        db.query(AgentExecution)
        .filter(AgentExecution.analysis_id == analysis_id, AgentExecution.agent_code == code)
        .first()
    )
    if execution is None or execution.status != AgentStatus.COMPLETED or not execution.output_json:
        raise RuntimeError(f"{code.value} agent has no completed output for analysis {analysis_id}")
    return execution.output_json


def _sensor_settings(analysis: Analysis) -> tuple[str | None, list]:
    """Date column and pollutant columns of the sensor CSV linked to the analysis."""
    for link in analysis.document_links:
        document = link.document
        if document is not None and document.document_type == DocumentType.SENSORS:
            path = Path(settings.UPLOAD_DIR) / document.storage_key
            if not path.is_file():
                return None, []  # Agent 3 reports the missing file itself
            # A PDF uploaded as sensor logs made Agent 3 fail with a raw decoding error
            if path.suffix.lower() != ".csv" or document.mime_type == "application/pdf":
                raise ValueError(
                    f"The sensor logs file ({document.original_filename}) is not a CSV file. "
                    "The factory must upload a CSV with one row per day (date, NOx, SO2, PM...)."
                )
            return detect_sensor_columns(read_csv_headers(path))
    return None, []
