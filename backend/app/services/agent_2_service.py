"""Service layer: links Agent 2 (emission extraction) to the database and analysis pipeline."""
from datetime import datetime, timezone
from pathlib import Path

from loguru import logger
from sqlalchemy.orm import Session

from app.agents.agent_2_emission import extract_emission_report
from app.agents.output_schemas.agent_2_schema import EmissionReport
# from app.core.config import settings  # unused since the storage path is in app/core/storage.py
from app.models.agent_execution import AgentExecution
from app.models.analysis import Analysis
from app.models.document import Document
from app.models.enums import AgentCode, AgentStatus, DocumentType
from app.core.storage import resolve_storage_path

AGENT_2_MODEL = "rule-based-extractor"
AGENT_2_PROMPT_VERSION = "agent_2_v1"


def execute_agent_2_for_analysis(
    db: Session,
    analysis_id: int,
) -> EmissionReport:
    """
    Run Agent 2 on an analysis:
    1. Retrieve the analysis and its associated factory
    2. Locate the linked EMISSION document
    3. Record AgentExecution as PROCESSING
    4. Run extract_emission_report on the document file
    5. Save output_json to AgentExecution and mark COMPLETED
    """
    analysis = db.query(Analysis).filter(Analysis.id == analysis_id).first()
    if analysis is None:
        raise ValueError(f"Analysis {analysis_id} not found")
    if analysis.application is None or analysis.application.factory is None:
        raise ValueError(f"Analysis {analysis_id} has no associated factory")

    factory = analysis.application.factory

    # Find the emission document from analysis.document_links or application.documents
    emission_doc = _get_emission_document(analysis)
    if emission_doc is None:
        raise ValueError(f"No emission document found for analysis {analysis_id}")

    file_path = _resolve_storage_path(emission_doc.storage_key)
    if not file_path.is_file():
        raise FileNotFoundError(
            f"Emission document file not found at {file_path} for analysis {analysis_id}"
        )

    # Manage AgentExecution record
    execution = (
        db.query(AgentExecution)
        .filter(
            AgentExecution.analysis_id == analysis_id,
            AgentExecution.agent_code == AgentCode.EMISSION,
        )
        .first()
    )
    if execution is not None and execution.status == AgentStatus.PROCESSING:
        raise RuntimeError(f"Agent 2 is already processing analysis {analysis_id}")

    if execution is None:
        execution = AgentExecution(
            analysis_id=analysis_id,
            agent_code=AgentCode.EMISSION,
        )
        db.add(execution)

    execution.status = AgentStatus.PROCESSING
    execution.output_json = None
    execution.error_message = None
    execution.model = AGENT_2_MODEL
    execution.prompt_version = AGENT_2_PROMPT_VERSION
    execution.started_at = datetime.now(timezone.utc)
    execution.finished_at = None
    db.commit()

    try:
        logger.info(
            f"Agent 2 - Extracting emissions from {file_path.name} for factory {factory.name} (id={factory.id})"
        )
        report = extract_emission_report(file_path, factory_id=factory.id)

        # execution.output_json = report.model_dump(mode="json")
        # Agent 3 reads this row with the Agent 2 contract (Agent2Output), which needs
        # "file" and "kind", the same keys as app/agents/run_agent2.run().
        execution.output_json = {
            "file": getattr(emission_doc, "original_filename", None) or file_path.name,
            "kind": "emission_report",
            **report.model_dump(mode="json"),
        }
        execution.status = AgentStatus.COMPLETED
        execution.finished_at = datetime.now(timezone.utc)
        db.commit()

        logger.info(
            f"Agent 2 completed for analysis {analysis_id}: status={report.status}, "
            f"{len(report.emissions)} emission values extracted"
        )
        return report

    except Exception as exc:
        db.rollback()
        failed_execution = (
            db.query(AgentExecution)
            .filter(
                AgentExecution.analysis_id == analysis_id,
                AgentExecution.agent_code == AgentCode.EMISSION,
            )
            .first()
        )
        if failed_execution is not None:
            failed_execution.status = AgentStatus.ERROR
            failed_execution.error_message = str(exc)
            failed_execution.finished_at = datetime.now(timezone.utc)
            try:
                db.commit()
            except Exception as persistence_error:
                logger.exception(
                    f"Could not persist Agent 2 failure for analysis {analysis_id}"
                )
                raise persistence_error from exc

        logger.exception(f"Agent 2 failed for analysis {analysis_id}")
        raise


def _get_emission_document(analysis: Analysis) -> Document | None:
    """Find the EMISSION document linked to the analysis or application."""
    # First check explicit analysis.document_links
    for link in analysis.document_links:
        doc = link.document
        if doc and _is_emission_type(doc.document_type):
            return doc

    # Fallback to application.documents
    if analysis.application and analysis.application.documents:
        for doc in analysis.application.documents:
            if _is_emission_type(doc.document_type):
                return doc

    return None


def _is_emission_type(doc_type: DocumentType | str) -> bool:
    if isinstance(doc_type, DocumentType):
        return doc_type == DocumentType.EMISSION
    return str(doc_type).upper() == DocumentType.EMISSION.value


# Old copy, kept for reference (now app/core/storage.resolve_storage_path):
# def _resolve_storage_path(storage_key: str) -> Path:
#     if not storage_key or not storage_key.strip():
#         raise ValueError("Document storage key must not be empty")
#
#     storage_root = Path(settings.UPLOAD_DIR).resolve()
#     path = (storage_root / storage_key).resolve()
#     try:
#         path.relative_to(storage_root)
#     except ValueError as exc:
#         raise ValueError("Document storage key resolves outside the upload directory") from exc
#     if path == storage_root:
#         raise ValueError("Document storage key must identify a file")
#     return path


def _resolve_storage_path(storage_key: str) -> Path:
    """Path of a stored file: the shared, strictest check of the backend."""
    return resolve_storage_path(storage_key)
