"""Unit tests for Agent 2 service layer (emission extraction persistence)."""
# from pathlib import Path  # unused
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.agents.output_schemas.agent_2_schema import Emission, EmissionReport, Period
from app.models.agent_execution import AgentExecution
from app.models.analysis import Analysis
# from app.models.document import Document  # unused
from app.models.enums import AgentCode, AgentStatus, DocumentType
from app.services import agent_2_service


class FakeQuery:
    def __init__(self, items):
        self.items = items if isinstance(items, list) else ([items] if items is not None else [])

    def filter(self, *conditions):
        return self

    def first(self):
        return self.items[0] if self.items else None


class FakeSession:
    def __init__(self, analysis=None, execution=None):
        self.analysis = analysis
        self.execution = execution
        self.added = []
        self.committed = False
        self.rolled_back = False

    def query(self, model):
        if model is Analysis:
            return FakeQuery([self.analysis] if self.analysis else [])
        if model is AgentExecution:
            return FakeQuery([self.execution] if self.execution else [])
        raise AssertionError(f"Unexpected query model: {model}")

    def add(self, item):
        self.added.append(item)
        if isinstance(item, AgentExecution):
            self.execution = item

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


def sample_analysis(doc_type=DocumentType.EMISSION, storage_key="applications/emission.pdf"):
    factory = SimpleNamespace(id=10, name="Atlas Cement Co.")
    document = SimpleNamespace(
        id=1,
        document_type=doc_type,
        storage_key=storage_key,
    )
    application = SimpleNamespace(
        id=100,
        factory=factory,
        documents=[document],
    )
    analysis = SimpleNamespace(
        id=1,
        application_id=100,
        application=application,
        document_links=[],
    )
    return analysis


def sample_emission_report():
    return EmissionReport(
        status="OK",
        factory_id=10,
        factory_name="Atlas Cement Co.",
        reporting_period=Period(),
        emissions=[
            Emission(pollutant="NOx", value=450.0, unit="mg/Nm3", confidence=0.95),
            Emission(pollutant="SO2", value=280.0, unit="mg/Nm3", confidence=0.95),
            Emission(pollutant="PM", value=22.0, unit="mg/Nm3", confidence=0.95),
        ],
        warnings=[],
    )


def test_execute_agent_2_success():
    analysis = sample_analysis()
    db = FakeSession(analysis=analysis)
    report = sample_emission_report()

    with patch.object(
        agent_2_service, "_resolve_storage_path", return_value=MagicMock(is_file=lambda: True)
    ), patch(
        "app.services.agent_2_service.extract_emission_report", return_value=report
    ):
        result = agent_2_service.execute_agent_2_for_analysis(db, 1)

    assert result.status == "OK"
    assert db.execution is not None
    assert db.execution.agent_code == AgentCode.EMISSION
    assert db.execution.status == AgentStatus.COMPLETED
    assert db.execution.output_json["status"] == "OK"
    assert len(db.execution.output_json["emissions"]) == 3
    assert db.committed is True


def test_execute_agent_2_missing_emission_document_raises_error():
    analysis = sample_analysis(doc_type=DocumentType.PERMIT)
    db = FakeSession(analysis=analysis)

    with pytest.raises(ValueError, match="No emission document found"):
        agent_2_service.execute_agent_2_for_analysis(db, 1)


def test_execute_agent_2_missing_file_raises_error():
    analysis = sample_analysis()
    db = FakeSession(analysis=analysis)

    with patch.object(
        agent_2_service, "_resolve_storage_path", return_value=MagicMock(is_file=lambda: False)
    ):
        with pytest.raises(FileNotFoundError, match="Emission document file not found"):
            agent_2_service.execute_agent_2_for_analysis(db, 1)


def test_execute_agent_2_already_processing_raises_error():
    analysis = sample_analysis()
    existing_execution = AgentExecution(
        analysis_id=1,
        agent_code=AgentCode.EMISSION,
        status=AgentStatus.PROCESSING,
    )
    db = FakeSession(analysis=analysis, execution=existing_execution)

    with patch.object(
        agent_2_service, "_resolve_storage_path", return_value=MagicMock(is_file=lambda: True)
    ):
        with pytest.raises(RuntimeError, match="already processing"):
            agent_2_service.execute_agent_2_for_analysis(db, 1)


def test_execute_agent_2_failure_records_error_status():
    analysis = sample_analysis()
    db = FakeSession(analysis=analysis)

    with patch.object(
        agent_2_service, "_resolve_storage_path", return_value=MagicMock(is_file=lambda: True)
    ), patch(
        "app.services.agent_2_service.extract_emission_report", side_effect=ValueError("Corrupt PDF table")
    ):
        with pytest.raises(ValueError, match="Corrupt PDF table"):
            agent_2_service.execute_agent_2_for_analysis(db, 1)

    assert db.execution.status == AgentStatus.ERROR
    assert "Corrupt PDF table" in db.execution.error_message
    assert db.rolled_back is True
