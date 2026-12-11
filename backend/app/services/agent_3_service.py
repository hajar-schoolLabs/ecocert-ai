"""Load Agent 3 inputs from an analysis and persist its execution result."""

from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from loguru import logger
from sqlalchemy.orm import Session

from app.agents.agent_3_checks import SensorColumnMetadata
from app.agents.document_readers import read_pdf_pages, read_sensor_csv
from app.agents.agent_3_verif import (
    FactoryContext,
    PDFDocumentInput,
    SensorDocumentInput,
    run_agent_3,
)
from app.agents.input_schemas.agent_2_contract import Agent2Output
from app.agents.output_schemas.agent_3_schema import Agent3VerificationOutput
from app.core.config import settings
from app.models.agent_execution import AgentExecution
from app.models.analysis import Analysis
from app.models.document import Document
from app.models.enums import AgentCode, AgentStatus, DocumentType
from app.core.storage import resolve_storage_path


AGENT_3_PROMPT_VERSION = "agent_3_v1"


def execute_agent_3_for_analysis(
    db: Session,
    analysis_id: int,
    agent_2_output: Agent2Output | dict[str, Any],
    *,
    evaluation_date: date,
    sensor_date_column: str | None = None,
    sensor_columns: Sequence[SensorColumnMetadata] = (),
) -> Agent3VerificationOutput:
    """Run Agent 3 for one analysis and store output_json on AgentExecution."""
    analysis = db.query(Analysis).filter(Analysis.id == analysis_id).first()
    if analysis is None:
        raise ValueError(f"Analysis {analysis_id} not found")
    if analysis.application is None or analysis.application.factory is None:
        raise ValueError(f"Analysis {analysis_id} has no associated factory")

    documents = _get_analysis_documents(analysis)
    execution = (
        db.query(AgentExecution)
        .filter(
            AgentExecution.analysis_id == analysis_id,
            AgentExecution.agent_code == AgentCode.VERIFICATION,
        )
        .first()
    )
    if execution is not None and execution.status == AgentStatus.PROCESSING:
        raise RuntimeError(f"Agent 3 is already processing analysis {analysis_id}")
    if execution is None:
        execution = AgentExecution(
            analysis_id=analysis_id,
            agent_code=AgentCode.VERIFICATION,
        )
        db.add(execution)

    execution.status = AgentStatus.PROCESSING
    execution.output_json = None
    execution.error_message = None
    execution.model = settings.active_llm_model
    execution.prompt_version = AGENT_3_PROMPT_VERSION
    execution.started_at = datetime.now(timezone.utc)
    execution.finished_at = None
    db.commit()

    try:
        permit = _read_pdf_document(documents.get(DocumentType.PERMIT))
        inspection = _read_pdf_document(documents.get(DocumentType.INSPECTION))

        sensor_document = documents.get(DocumentType.SENSORS)
        sensors = None
        if sensor_document is not None:
            sensors = SensorDocumentInput(
                source_key=sensor_document.storage_key,
                data=read_sensor_csv(_resolve_storage_path(sensor_document.storage_key)),
                date_column=sensor_date_column or "",
                pollutant_columns=sensor_columns,
            )

        emission_document = documents.get(DocumentType.EMISSION)
        factory = analysis.application.factory
        result = run_agent_3(
            agent_2_output,
            factory_context=FactoryContext(
                factory_id=factory.id,
                name=factory.name,
            ),
            evaluation_date=evaluation_date,
            permit=permit,
            inspection=inspection,
            sensors=sensors,
            emission_source_key=(
                emission_document.storage_key if emission_document is not None else None
            ),
        )

        execution.output_json = result.model_dump(mode="json")
        execution.status = AgentStatus.COMPLETED
        execution.finished_at = datetime.now(timezone.utc)
        db.commit()
        return result
    except Exception as exc:
        db.rollback()
        failed_execution = (
            db.query(AgentExecution)
            .filter(
                AgentExecution.analysis_id == analysis_id,
                AgentExecution.agent_code == AgentCode.VERIFICATION,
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
                    "Could not persist Agent 3 failure for analysis {}",
                    analysis_id,
                )
                raise persistence_error from exc
        logger.exception("Agent 3 failed for analysis {}", analysis_id)
        raise


def _get_analysis_documents(analysis: Analysis) -> dict[DocumentType, Document]:
    documents = {}
    for link in analysis.document_links:
        document = link.document
        if document is None:
            raise ValueError(f"Analysis {analysis.id} has a missing document link")
        if document.application_id != analysis.application_id:
            raise ValueError(
                f"Document {document.id} does not belong to analysis {analysis.id}"
            )
        document_type = document.document_type
        if not isinstance(document_type, DocumentType):
            try:
                document_type = DocumentType(document_type)
            except ValueError as exc:
                raise ValueError(
                    f"Document {document.id} has unsupported type {document_type!r}"
                ) from exc
        if document_type in documents:
            raise ValueError(
                f"Analysis {analysis.id} has multiple linked {document_type.value} documents"
            )
        documents[document_type] = document
    return documents


def _read_pdf_document(document: Document | None) -> PDFDocumentInput | None:
    if document is None:
        return None
    return PDFDocumentInput(
        source_key=document.storage_key,
        pages=read_pdf_pages(_resolve_storage_path(document.storage_key)),
    )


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
