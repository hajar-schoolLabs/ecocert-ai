from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.agents.agent_3_checks import SensorColumnMetadata
from app.agents.document_readers import CSVData
from app.agents.input_schemas.agent_2_contract import Agent2Output
from app.agents.output_schemas.agent_3_schema import Agent3VerificationOutput
from app.models.agent_execution import AgentExecution
from app.models.analysis import Analysis
from app.models.enums import AgentCode, AgentStatus, DocumentType
from app.services import agent_3_service


def _agent_2_output():
    return Agent2Output(
        file="report.pdf",
        kind="emission_report",
        schema_version="1.0",
        status="OK",
        factory_id=None,
    )


def _analysis(documents=()):
    return SimpleNamespace(
        id=41,
        application_id=19,
        application=SimpleNamespace(
            factory=SimpleNamespace(id=7, name="Example Factory")
        ),
        document_links=[
            SimpleNamespace(document=document) for document in documents
        ],
    )


def _document(document_id, document_type, storage_key, application_id=19):
    return SimpleNamespace(
        id=document_id,
        document_type=document_type,
        storage_key=storage_key,
        application_id=application_id,
    )


def _make_db(analysis):
    db = MagicMock()
    analysis_query = MagicMock()
    analysis_query.filter.return_value.first.return_value = analysis
    execution_query = MagicMock()
    execution_record = {}
    execution_query.filter.return_value.first.side_effect = lambda: execution_record.get(
        "execution"
    )

    def add(record):
        if isinstance(record, AgentExecution):
            execution_record["execution"] = record

    db.query.side_effect = {
        Analysis: analysis_query,
        AgentExecution: execution_query,
    }.__getitem__
    db.add.side_effect = add
    return db, execution_record


def test_execute_agent_3_loads_linked_documents_and_persists_result(
    monkeypatch,
    tmp_path,
):
    documents = [
        _document(1, DocumentType.EMISSION, "reports/emission.pdf"),
        _document(2, DocumentType.PERMIT, "permits/current.pdf"),
        _document(3, DocumentType.INSPECTION, "inspections/latest.pdf"),
        _document(4, DocumentType.SENSORS, "sensors/daily.csv"),
    ]
    db, execution_record = _make_db(_analysis(documents))
    pdf_pages = [SimpleNamespace(page_number=1, text="Evidence")]
    csv_data = CSVData(headers=("date", "nox"), rows=())
    read_pdf = MagicMock(return_value=pdf_pages)
    read_csv = MagicMock(return_value=csv_data)
    run_agent = MagicMock(
        return_value=Agent3VerificationOutput(
            documents=[],
            inconsistencies=[],
            documentary_status="needs_review",
        )
    )
    monkeypatch.setattr(agent_3_service.settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(agent_3_service, "read_pdf_pages", read_pdf)
    monkeypatch.setattr(agent_3_service, "read_sensor_csv", read_csv)
    monkeypatch.setattr(agent_3_service, "run_agent_3", run_agent)
    columns = [SensorColumnMetadata(pollutant="NOx", column="nox", unit="mg/Nm3")]

    result = agent_3_service.execute_agent_3_for_analysis(
        db,
        41,
        _agent_2_output(),
        evaluation_date=date(2025, 2, 1),
        sensor_date_column="date",
        sensor_columns=columns,
    )

    assert result.documentary_status == "needs_review"
    assert read_pdf.call_count == 2
    assert read_csv.call_args.args[0] == tmp_path / "sensors" / "daily.csv"
    args, kwargs = run_agent.call_args
    assert args == (_agent_2_output(),)
    assert kwargs["factory_context"].factory_id == 7
    assert kwargs["evaluation_date"] == date(2025, 2, 1)
    assert kwargs["permit"].source_key == "permits/current.pdf"
    assert kwargs["inspection"].source_key == "inspections/latest.pdf"
    assert kwargs["sensors"].source_key == "sensors/daily.csv"
    assert kwargs["sensors"].date_column == "date"
    assert kwargs["sensors"].pollutant_columns == columns
    assert kwargs["emission_source_key"] == "reports/emission.pdf"

    execution = execution_record["execution"]
    assert execution.agent_code == AgentCode.VERIFICATION
    assert execution.status == AgentStatus.COMPLETED
    assert execution.output_json == result.model_dump(mode="json")
    assert execution.model == agent_3_service.settings.OLLAMA_MODEL
    assert execution.prompt_version == agent_3_service.AGENT_3_PROMPT_VERSION
    assert execution.finished_at is not None
    assert db.commit.call_count == 2


def test_execute_agent_3_marks_execution_error_and_reraises(monkeypatch):
    db, execution_record = _make_db(_analysis())
    monkeypatch.setattr(
        agent_3_service,
        "run_agent_3",
        MagicMock(side_effect=RuntimeError("extraction failed")),
    )

    with pytest.raises(RuntimeError, match="extraction failed"):
        agent_3_service.execute_agent_3_for_analysis(
            db,
            41,
            _agent_2_output(),
            evaluation_date=date(2025, 2, 1),
        )

    execution = execution_record["execution"]
    assert execution.status == AgentStatus.ERROR
    assert execution.error_message == "extraction failed"
    assert execution.finished_at is not None
    db.rollback.assert_called_once_with()
    assert db.commit.call_count == 2


def test_execute_agent_3_rejects_storage_keys_outside_upload_directory(
    monkeypatch,
    tmp_path,
):
    monkeypatch.setattr(agent_3_service.settings, "UPLOAD_DIR", str(tmp_path))

    with pytest.raises(ValueError, match="outside the upload directory"):
        agent_3_service._resolve_storage_path("../outside.pdf")


def test_execute_agent_3_rejects_linked_document_from_another_application():
    analysis = _analysis(
        [_document(1, DocumentType.PERMIT, "permit.pdf", application_id=20)]
    )
    db, _ = _make_db(analysis)

    with pytest.raises(ValueError, match="does not belong"):
        agent_3_service.execute_agent_3_for_analysis(
            db,
            41,
            _agent_2_output(),
            evaluation_date=date(2025, 2, 1),
        )

    db.commit.assert_not_called()


def test_execute_agent_3_refuses_duplicate_document_types():
    analysis = _analysis(
        [
            _document(1, DocumentType.PERMIT, "permit-old.pdf"),
            _document(2, DocumentType.PERMIT, "permit-new.pdf"),
        ]
    )
    db, _ = _make_db(analysis)

    with pytest.raises(ValueError, match="multiple linked PERMIT documents"):
        agent_3_service.execute_agent_3_for_analysis(
            db,
            41,
            _agent_2_output(),
            evaluation_date=date(2025, 2, 1),
        )

    db.commit.assert_not_called()
