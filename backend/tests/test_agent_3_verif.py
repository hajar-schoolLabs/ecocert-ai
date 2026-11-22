from datetime import date, timedelta

import pytest

from app.agents import agent_3_verif
from app.agents.agent_3_verif import FactoryContext, PDFDocumentInput, run_agent_3
from app.agents.agent_3_checks import SensorColumnMetadata
from app.agents.document_readers import CSVData, CSVRecord, PDFPageText
from app.agents.input_schemas.agent_2_contract import Agent2Output
from app.agents.output_schemas.agent_3_schema import ExtractedDocumentFacts


def _agent_2_output(warnings=None, needs_review=True):
    return Agent2Output.model_validate(
        {
            "file": "report.pdf",
            "kind": "emission_report",
            "schema_version": "1.0",
            "status": "OK",
            "factory_id": None,
            "emissions": [
                {
                    "pollutant": "NOx",
                    "value": 10,
                    "unit": "mg/Nm3",
                    "needs_review": needs_review,
                    "source_page": 1,
                    "source_text": "NOx result",
                }
            ],
            "warnings": warnings,
        }
    )


def _record(row_number, day, value):
    return CSVRecord(
        row_number=row_number,
        values={"date": day, "NOx": value},
        extra_values=(),
    )


def _permit_facts(expiry_date, factory_name="Factory Context"):
    return ExtractedDocumentFacts(
        factory_name=factory_name,
        factory_name_evidence={"page": 1, "quote": factory_name},
        expiry_date=expiry_date,
        expiry_date_evidence=(
            {"page": 1, "quote": "Permit expiry date"} if expiry_date else None
        ),
    )


def _fixed_extractor(facts):
    def extract(document_type, pages):
        assert document_type in {"permit", "inspection_report"}
        assert pages
        return facts

    return extract


def test_agent_3_uses_factory_context_evaluation_date_and_preserves_flags(monkeypatch):
    monkeypatch.setattr(
        agent_3_verif,
        "run_agent_3_document_extraction",
        _fixed_extractor(_permit_facts(date(2024, 12, 31))),
    )

    result = run_agent_3(
        _agent_2_output(warnings=["Review emission source"], needs_review=True),
        factory_context=FactoryContext(factory_id=7, name="Factory Context"),
        evaluation_date=date(2025, 1, 1),
        permit=PDFDocumentInput(
            source_key="permits/permit.pdf",
            pages=[PDFPageText(1, "Factory Context Permit expiry date")],
        ),
        inspection=None,
        sensors=None,
        emission_source_key="emissions/report.pdf",
    )

    permit = result.documents[0]
    assert permit.status == "expired"
    assert permit.factory_name == "Factory Context"
    assert permit.evidence[0].source_key == "permits/permit.pdf"
    assert result.documentary_status == "needs_review"
    assert result.agent_2_review_flags[0].needs_review is True
    assert result.agent_2_review_flags[0].evidence.source_key == "emissions/report.pdf"
    assert result.warnings == ["Review emission source"]


def test_future_expiry_is_not_labeled_valid_and_identity_difference_needs_review(
    monkeypatch,
):
    monkeypatch.setattr(
        agent_3_verif,
        "run_agent_3_document_extraction",
        _fixed_extractor(
            _permit_facts(
                date(2027, 12, 31),
                factory_name="Different Factory Name",
            )
        ),
    )

    result = run_agent_3(
        _agent_2_output(warnings=None, needs_review=False),
        factory_context=FactoryContext(factory_id=7, name="Factory Context"),
        evaluation_date=date(2025, 1, 1),
        permit=PDFDocumentInput(
            source_key="permits/permit.pdf",
            pages=[
                PDFPageText(
                    1,
                    "Different Factory Name Permit expiry date",
                )
            ],
        ),
        inspection=None,
        sensors=None,
    )

    assert result.documents[0].status == "needs_review"
    assert any("differs from the backend" in reason for reason in result.documents[0].review_reasons)
    assert result.warnings is None


def test_inspection_date_is_not_reused_as_issue_date(monkeypatch):
    facts = ExtractedDocumentFacts(
        factory_name="Factory Context",
        factory_name_evidence={"page": 1, "quote": "Factory Context"},
        issue_date=date(2024, 6, 15),
        issue_date_evidence={"page": 1, "quote": "Inspection on 15 June 2024"},
        inspection_date=date(2024, 6, 15),
        inspection_date_evidence={"page": 1, "quote": "Inspection on 15 June 2024"},
        conclusion="Compliant",
        conclusion_evidence={"page": 1, "quote": "Conclusion: Compliant"},
    )
    monkeypatch.setattr(
        agent_3_verif,
        "run_agent_3_document_extraction",
        _fixed_extractor(facts),
    )

    result = run_agent_3(
        _agent_2_output(warnings=None, needs_review=False),
        factory_context=FactoryContext(factory_id=7, name="Factory Context"),
        evaluation_date=date(2025, 1, 1),
        permit=None,
        inspection=PDFDocumentInput(
            source_key="inspections/report.pdf",
            pages=[
                PDFPageText(
                    1,
                    "Factory Context Inspection on 15 June 2024 "
                    "Conclusion: Compliant",
                )
            ],
        ),
        sensors=None,
    )

    inspection = result.documents[1]
    assert inspection.inspection_date == date(2024, 6, 15)
    assert inspection.issue_date is None
    assert inspection.status == "facts_extracted"
    assert inspection.review_reasons == []


def test_unverified_ollama_violation_is_not_reported_as_documentary_fact(
    monkeypatch,
):
    facts = ExtractedDocumentFacts(
        factory_name="Factory Context",
        factory_name_evidence={"page": 1, "quote": "Factory Context"},
        inspection_date=date(2024, 6, 15),
        inspection_date_evidence={"page": 1, "quote": "Inspection on 15 June 2024"},
        conclusion="Compliant",
        conclusion_evidence={"page": 1, "quote": "Conclusion: Compliant"},
        violations=[
            {
                "text": "No violations explicitly stated",
                "evidence": {
                    "page": 1,
                    "quote": "No violations explicitly stated in the document",
                },
            }
        ],
    )
    monkeypatch.setattr(
        agent_3_verif,
        "run_agent_3_document_extraction",
        _fixed_extractor(facts),
    )

    result = run_agent_3(
        _agent_2_output(warnings=None, needs_review=False),
        factory_context=FactoryContext(factory_id=7, name="Factory Context"),
        evaluation_date=date(2025, 1, 1),
        permit=None,
        inspection=PDFDocumentInput(
            source_key="inspections/report.pdf",
            pages=[
                PDFPageText(
                    1,
                    "Factory Context Inspection on 15 June 2024 "
                    "Conclusion: Compliant",
                )
            ],
        ),
        sensors=None,
    )

    inspection = result.documents[1]
    assert inspection.violations == []
    assert inspection.status == "needs_review"
    assert any(
        "could not be verified against its cited PDF text" in reason
        for reason in inspection.review_reasons
    )


def test_missing_expiry_and_unreadable_inspection_require_review(monkeypatch):
    monkeypatch.setattr(
        agent_3_verif,
        "run_agent_3_document_extraction",
        _fixed_extractor(_permit_facts(None)),
    )

    result = run_agent_3(
        _agent_2_output(warnings=None, needs_review=False),
        factory_context=FactoryContext(factory_id=7, name="Factory Context"),
        evaluation_date=date(2025, 1, 1),
        permit=PDFDocumentInput(
            source_key="permits/permit.pdf",
            pages=[PDFPageText(1, "Permit text")],
        ),
        inspection=PDFDocumentInput(
            source_key="inspections/report.pdf",
            pages=[PDFPageText(1, "")],
        ),
        sensors=None,
    )

    assert result.documents[0].status == "needs_review"
    assert any("expiry date was not found" in reason for reason in result.documents[0].review_reasons)
    assert result.documents[1].status == "needs_review"
    assert any("no extractable text" in reason for reason in result.documents[1].review_reasons)


def test_agent_3_returns_sensor_coverage_without_a_certification_decision():
    start = date(2024, 1, 1)
    rows = tuple(
        CSVRecord(
            row_number=index + 2,
            values={
                "date": (start + timedelta(days=index)).isoformat(),
                "NOx": "10",
            },
            extra_values=(),
        )
        for index in range(366)
    )
    agent_2 = Agent2Output.model_validate(
        {
            "file": "report.pdf",
            "kind": "emission_report",
            "schema_version": "1.0",
            "status": "OK",
            "factory_id": None,
            "reporting_period": {"start": "2024-01-01", "end": "2024-12-31"},
            "emissions": [
                {
                    "pollutant": "NOx",
                    "value": 10,
                    "unit": "mg/Nm3",
                    "period": "2024",
                    "aggregation": "annual_mean",
                    "reported_limit": 0,
                    "needs_review": False,
                }
            ],
        }
    )

    result = run_agent_3(
        agent_2,
        factory_context=FactoryContext(factory_id=7, name="Factory Context"),
        evaluation_date=date(2025, 1, 1),
        permit=None,
        inspection=None,
        sensors=agent_3_verif.SensorDocumentInput(
            source_key="sensors/log.csv",
            data=CSVData(headers=("date", "NOx"), rows=rows),
            date_column="date",
            pollutant_columns=[
                SensorColumnMetadata("NOx", "NOx", "mg/Nm3"),
            ],
        ),
        emission_source_key="emissions/report.pdf",
    )

    sensor_document = result.documents[2]
    assert sensor_document.sensor_coverage[0].pollutant == "NOx"
    assert sensor_document.sensor_coverage[0].coverage_complete is True
    assert sensor_document.sensor_coverage[0].mean_value == 10.0
    assert sensor_document.sensor_coverage[0].period_start == date(2024, 1, 1)
    assert sensor_document.sensor_coverage[0].period_end == date(2024, 12, 31)
    assert result.inconsistencies == []
    assert result.documentary_status == "needs_review"


@pytest.mark.parametrize(
    ("start", "end", "reason"),
    [
        ("2024-12-31", "2024-01-01", "start is after its end"),
        ("not-a-date", "2024-12-31", "dates are missing or invalid"),
        (None, "2024-12-31", "dates are missing or invalid"),
    ],
)
def test_invalid_reporting_period_needs_review_without_guessing_sensor_dates(
    start,
    end,
    reason,
):
    agent_2 = Agent2Output.model_validate(
        {
            "file": "report.pdf",
            "kind": "emission_report",
            "schema_version": "1.0",
            "status": "OK",
            "factory_id": None,
            "reporting_period": {
                "start": start,
                "end": end,
            },
            "emissions": [
                {
                    "pollutant": "NOx",
                    "value": 10,
                    "unit": "mg/Nm3",
                    "period": "2024",
                    "aggregation": "annual_mean",
                }
            ],
        }
    )

    result = run_agent_3(
        agent_2,
        factory_context=FactoryContext(factory_id=7, name="Factory Context"),
        evaluation_date=date(2025, 1, 1),
        permit=None,
        inspection=None,
        sensors=agent_3_verif.SensorDocumentInput(
            source_key="sensors/log.csv",
            data=CSVData(
                headers=("date", "NOx"),
                rows=(_record(2, "2024-12-31", "9"),),
            ),
            date_column="date",
            pollutant_columns=[
                SensorColumnMetadata("NOx", "NOx", "mg/Nm3"),
            ],
        ),
    )

    sensor_document = result.documents[2]
    assert sensor_document.status == "needs_review"
    assert sensor_document.sensor_coverage == []
    assert any(reason in review_reason for review_reason in sensor_document.review_reasons)
    assert result.inconsistencies == []


def test_partial_annual_coverage_returns_an_indicative_difference():
    agent_2 = Agent2Output.model_validate(
        {
            "file": "report.pdf",
            "kind": "emission_report",
            "schema_version": "1.0",
            "status": "OK",
            "factory_id": None,
            "reporting_period": {"start": "2024-01-01", "end": "2024-12-31"},
            "emissions": [
                {
                    "pollutant": "NOx",
                    "value": 10,
                    "unit": "mg/Nm3",
                    "period": "2024",
                    "aggregation": "annual_mean",
                }
            ],
        }
    )

    result = run_agent_3(
        agent_2,
        factory_context=FactoryContext(factory_id=7, name="Factory Context"),
        evaluation_date=date(2025, 1, 1),
        permit=None,
        inspection=None,
        sensors=agent_3_verif.SensorDocumentInput(
            source_key="sensors/log.csv",
            data=CSVData(
                headers=("date", "NOx"),
                rows=(_record(2, "2024-01-01", "9"),),
            ),
            date_column="date",
            pollutant_columns=[
                SensorColumnMetadata("NOx", "NOx", "mg/Nm3"),
            ],
        ),
    )

    finding = result.inconsistencies[0]
    assert finding.measured == 9.0
    assert finding.is_indicative is True
    assert finding.severity is None
    assert finding.measured_aggregation == "mean_of_available_daily_means"
    assert any("incomplete" in reason for reason in finding.review_reasons)
    assert result.documents[2].status == "needs_review"
    assert result.documents[2].sensor_coverage[0].available_days == 1
    assert result.documentary_status == "needs_review"


def test_non_ok_agent_2_status_prevents_sensor_comparison(monkeypatch):
    def unexpected_comparison(*args, **kwargs):
        raise AssertionError(f"Non-OK Agent 2 output was compared: {args}, {kwargs}")

    monkeypatch.setattr(
        agent_3_verif,
        "compare_emissions_to_sensors",
        unexpected_comparison,
    )
    agent_2 = Agent2Output.model_validate(
        {
            "file": "report.pdf",
            "kind": "emission_report",
            "schema_version": "1.0",
            "status": "REVIEW",
            "factory_id": None,
            "reporting_period": {"start": "2024-01-01", "end": "2024-01-01"},
            "emissions": [
                {
                    "pollutant": "NOx",
                    "value": 10,
                    "unit": "mg/Nm3",
                    "period": "2024-01-01",
                    "aggregation": "daily_mean",
                }
            ],
        }
    )

    result = run_agent_3(
        agent_2,
        factory_context=FactoryContext(factory_id=7, name="Factory Context"),
        evaluation_date=date(2025, 1, 1),
        permit=None,
        inspection=None,
        sensors=agent_3_verif.SensorDocumentInput(
            source_key="sensors/log.csv",
            data=CSVData(
                headers=("date", "NOx"),
                rows=(_record(2, "2024-01-01", "9"),),
            ),
            date_column="date",
            pollutant_columns=[
                SensorColumnMetadata("NOx", "NOx", "mg/Nm3"),
            ],
        ),
    )

    assert result.inconsistencies == []
    assert any("output status is 'REVIEW'" in reason for reason in result.documents[2].review_reasons)
