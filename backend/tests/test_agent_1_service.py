"""Tests for the Agent 1 service."""
from types import SimpleNamespace
from unittest.mock import patch

from app.agents.output_schemas.agent_1_schema import StandardCriteria
from app.models.standard_version import StandardVersion
from app.services import agent_1_service


class FakeQuery:
    def __init__(self, items):
        self.items = items

    def filter(self, *args):
        return self

    def first(self):
        return self.items[0] if self.items else None


class FakeSession:
    def __init__(self, version):
        self.version = version
        self.committed = False
        self.rolled_back = False
        self.fail_commit = False

    def query(self, model):
        if model is StandardVersion:
            return FakeQuery([self.version] if self.version else [])
        raise AssertionError(f"Unexpected model query: {model}")

    def commit(self):
        if self.fail_commit:
            raise RuntimeError("commit failed")
        self.committed = True

    def rollback(self):
        self.rolled_back = True


def sample_criteria():
    return StandardCriteria(
        standard_name="World Bank Cement EHS",
        sector="cement",
        pollutants={"NOx": 450.0, "SO2": 400.0, "PM": 50.0},
        permit_required=None,
        inspection_required=False,
        additional_pollutants={"HCl": 10.0, "HF": None, "TOC": None},
        additional_requirements=["Continuous monitoring"],
    )


def test_execute_agent_1_for_version_stores_only_extracted_criteria():
    version = SimpleNamespace(
        id=5,
        standard_id=1,
        version_number=1,
        source_document_key="standards/cement.pdf",
        extracted_criteria=None,
    )
    db = FakeSession(version)
    criteria = sample_criteria()

    with patch.object(
        agent_1_service,
        "_extract_pdf_text",
        return_value="Dummy standard text content with limits.",
    ), patch(
        "app.agents.agent_1_std.run_agent_1",
        return_value=criteria,
    ):
        output = agent_1_service.execute_agent_1_for_version(db, 1, 1)

    assert output == criteria.to_db_format()
    assert version.extracted_criteria == output
    assert db.committed is True
    assert db.rolled_back is False


def test_execute_agent_1_rolls_back_failed_database_commit():
    version = SimpleNamespace(
        id=5,
        standard_id=1,
        version_number=1,
        source_document_key="standards/cement.pdf",
        extracted_criteria=None,
    )
    db = FakeSession(version)
    db.fail_commit = True

    with patch.object(
        agent_1_service,
        "_extract_pdf_text",
        return_value="Dummy standard text content with limits.",
    ), patch(
        "app.agents.agent_1_std.run_agent_1",
        return_value=sample_criteria(),
    ):
        try:
            agent_1_service.execute_agent_1_for_version(db, 1, 1)
        except RuntimeError as exc:
            assert str(exc) == "commit failed"
        else:
            raise AssertionError("Expected commit failure")

    assert version.extracted_criteria is not None
    assert db.rolled_back is True
