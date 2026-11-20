import json
from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.agents.input_schemas.agent_2_contract import Agent2Output, ReportingPeriod
from app.agents.output_schemas.agent_3_schema import (
    Agent3VerificationOutput,
    SensorCoverage,
)


FIXTURE_PATH = Path(__file__).parent / "fixtures" / "agent_2_emission_output.json"


def test_agent_2_fixture_matches_input_contract():
    payload = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))

    output = Agent2Output.model_validate(payload)

    assert output.factory_id is None
    assert output.emissions[0].value == 450.0
    assert output.emissions[0].reported_limit == 600.0


def test_reporting_period_preserves_invalid_dates_for_agent_3_review():
    reversed_period = ReportingPeriod(start="2024-12-31", end="2024-01-01")
    malformed_period = ReportingPeriod(start="not-a-date", end="2024-12-31")

    assert reversed_period.start == date(2024, 12, 31)
    assert reversed_period.end == date(2024, 1, 1)
    assert malformed_period.start is None


def test_agent_2_emission_rejects_non_finite_values_and_invalid_source_page():
    base = {
        "file": "report.pdf",
        "kind": "emission_report",
        "schema_version": "1.0",
        "status": "OK",
        "factory_id": None,
    }

    with pytest.raises(ValidationError):
        Agent2Output.model_validate(
            {**base, "emissions": [{"value": float("nan")}]}
        )

    with pytest.raises(ValidationError):
        Agent2Output.model_validate(
            {**base, "emissions": [{"source_page": 0}]}
        )


def test_output_keeps_open_status_values_and_nullable_severity():
    result = Agent3VerificationOutput.model_validate(
        {
            "documents": [{"type": "permit", "status": "awaiting_review"}],
            "inconsistencies": [{"type": "value_mismatch", "severity": None}],
            "documentary_status": "needs_review",
        }
    )

    assert result.documents[0].status == "awaiting_review"
    assert result.inconsistencies[0].severity is None


def test_sensor_coverage_rejects_negative_counts_and_reversed_periods():
    with pytest.raises(ValidationError):
        SensorCoverage(available_days=-1)

    with pytest.raises(ValidationError):
        SensorCoverage(period_start="2024-12-31", period_end="2024-01-01")
