import json
import sys
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.agents import agent_3_extraction
from app.agents.document_readers import PDFPageText
from app.agents.output_schemas.agent_3_schema import ExtractedDocumentFacts


def _facts_json():
    return json.dumps(
        {
            "factory_name": "Factory in document",
            "factory_name_evidence": {
                "page": 1,
                "quote": "Factory: Factory in document",
            },
            "document_reference": None,
            "document_reference_evidence": None,
            "issue_date": None,
            "issue_date_evidence": None,
            "expiry_date": "2027-12-31",
            "expiry_date_evidence": {
                "page": 2,
                "quote": "Valid until 31 December 2027",
            },
            "inspection_date": None,
            "inspection_date_evidence": None,
            "conclusion": None,
            "conclusion_evidence": None,
            "violations": [],
        }
    )


def test_extraction_uses_configured_ollama_and_page_citations(monkeypatch):
    calls = {}

    class FakeClient:
        def __init__(self, host):
            calls["host"] = host

        def chat(self, **kwargs):
            calls["request"] = kwargs
            return {"message": {"content": _facts_json()}}

    monkeypatch.setitem(sys.modules, "ollama", SimpleNamespace(Client=FakeClient))
    monkeypatch.setattr(agent_3_extraction.settings, "OLLAMA_HOST", "http://ollama.test")
    monkeypatch.setattr(agent_3_extraction.settings, "OLLAMA_MODEL", "test-model")

    result = agent_3_extraction.run_agent_3_document_extraction(
        "permit",
        [PDFPageText(page_number=1, text="Factory: Factory in document")],
    )

    request = calls["request"]
    assert calls["host"] == "http://ollama.test"
    assert request["model"] == "test-model"
    assert request["format"] == ExtractedDocumentFacts.model_json_schema()
    assert "--- PAGE 1 ---" in request["messages"][0]["content"]
    assert "Never copy it into issue_date" in request["messages"][0]["content"]
    assert "Do not add general cautions" in request["messages"][0]["content"]
    assert result.factory_name == "Factory in document"
    assert result.expiry_date.isoformat() == "2027-12-31"


def test_extraction_rejects_unsupported_or_empty_documents():
    with pytest.raises(ValueError, match="Unsupported document type"):
        agent_3_extraction.run_agent_3_document_extraction("sensor", [])

    with pytest.raises(ValueError, match="no readable pages"):
        agent_3_extraction.run_agent_3_document_extraction("permit", [])

    with pytest.raises(ValueError, match="no extractable text"):
        agent_3_extraction.run_agent_3_document_extraction(
            "permit",
            [PDFPageText(page_number=1, text="  ")],
        )


def test_extracted_facts_require_citations_and_keep_absent_facts_null():
    with pytest.raises(ValidationError, match="requires a source citation"):
        ExtractedDocumentFacts(factory_name="Factory in document")

    result = ExtractedDocumentFacts.model_validate_json(_facts_json())

    assert result.issue_date is None
    assert result.expiry_date.isoformat() == "2027-12-31"


def test_extracted_facts_reject_unstructured_general_warnings():
    payload = json.loads(_facts_json())
    payload["warnings"] = ["Check whether the permit is fully valid."]

    with pytest.raises(ValidationError, match="warnings"):
        ExtractedDocumentFacts.model_validate(payload)


def test_extraction_surfaces_invalid_model_json(monkeypatch):
    class FakeClient:
        def __init__(self, host):
            pass

        def chat(self, **_kwargs):
            return {"message": {"content": "not-json"}}

    monkeypatch.setitem(sys.modules, "ollama", SimpleNamespace(Client=FakeClient))

    with pytest.raises(ValueError, match="Invalid document facts"):
        agent_3_extraction.run_agent_3_document_extraction(
            "inspection_report",
            [PDFPageText(page_number=1, text="Inspection details")],
        )
