from datetime import date, timedelta
from decimal import Decimal

from app.agents.agent_3_checks import (
    SensorColumnMetadata,
    aggregate_sensor_readings,
    compare_emissions_to_sensors,
)
from app.agents.document_readers import CSVData, CSVRecord
from app.agents.input_schemas.agent_2_contract import Agent2Output


def _record(row_number, day, value):
    return CSVRecord(
        row_number=row_number,
        values={"date": day, "NOx": value},
        extra_values=(),
    )


def _agent_2_output(emission, start="2024-01-01", end="2024-12-31"):
    return Agent2Output.model_validate(
        {
            "file": "report.pdf",
            "kind": "emission_report",
            "schema_version": "1.0",
            "status": "OK",
            "factory_id": None,
            "reporting_period": {"start": start, "end": end},
            "emissions": [emission],
        }
    )


def _full_year_data(value):
    start = date(2024, 1, 1)
    rows = tuple(
        _record(index + 2, (start + timedelta(days=index)).isoformat(), value)
        for index in range(366)
    )
    return CSVData(headers=("date", "NOx"), rows=rows)


def test_aggregation_preserves_zero_and_uses_explicit_unit_metadata():
    data = CSVData(
        headers=("date", "NOx"),
        rows=(_record(2, "2024-01-01", "0"),),
    )

    result = aggregate_sensor_readings(
        data,
        period_start=date(2024, 1, 1),
        period_end=date(2024, 1, 1),
        date_column="date",
        sensor_columns=[SensorColumnMetadata("NOx", "NOx", "mg/Nm3")],
    )[0]

    assert result.mean == Decimal(0)
    assert result.unit == "mg/Nm3"
    assert result.coverage.available_days == 1
    assert result.coverage.coverage_complete is True


def test_aggregation_reports_missing_duplicate_unusable_and_invalid_records():
    data = CSVData(
        headers=("date", "NOx"),
        rows=(
            _record(2, "2024-01-01", "1"),
            _record(3, "2024-01-02", "2"),
            _record(4, "2024-01-02", "3"),
            _record(5, "2024-01-03", ""),
            _record(6, "not-a-date", "4"),
        ),
    )

    result = aggregate_sensor_readings(
        data,
        period_start=date(2024, 1, 1),
        period_end=date(2024, 1, 4),
        date_column="date",
        sensor_columns=[SensorColumnMetadata("NOx", "NOx", "mg/Nm3")],
    )[0]

    assert result.coverage.available_days == 1
    assert result.coverage.missing_days == 1
    assert result.coverage.duplicate_days == 1
    assert result.coverage.unusable_days == 1
    assert result.coverage.invalid_date_records == 1
    assert result.coverage.coverage_complete is False
    assert result.mean == Decimal(1)


def test_aggregation_uses_available_days_inside_any_requested_period():
    data = CSVData(
        headers=("date", "NOx"),
        rows=(
            _record(2, "2024-01-01", "100"),
            _record(3, "2024-01-02", "2"),
            _record(4, "2024-01-03", "4"),
            _record(5, "2024-01-03", "100"),
            _record(6, "2024-01-05", "6"),
            _record(7, "2024-01-06", "100"),
        ),
    )

    result = aggregate_sensor_readings(
        data,
        period_start=date(2024, 1, 2),
        period_end=date(2024, 1, 5),
        date_column="date",
        sensor_columns=[SensorColumnMetadata("NOx", "NOx", "mg/Nm3")],
    )[0]

    assert result.mean == Decimal(4)
    assert result.coverage.mean_value == 4.0
    assert result.coverage.period_start == date(2024, 1, 2)
    assert result.coverage.period_end == date(2024, 1, 5)
    assert result.coverage.requested_period_start == date(2024, 1, 2)
    assert result.coverage.requested_period_end == date(2024, 1, 5)
    assert result.coverage.expected_days == 4
    assert result.coverage.available_days == 2
    assert result.coverage.duplicate_days == 1
    assert result.coverage.coverage_complete is False
    assert result.aggregation == "mean_of_available_daily_means"


def test_annual_mismatch_has_sources_and_no_automatic_severity():
    aggregate = aggregate_sensor_readings(
        _full_year_data("9"),
        period_start=date(2024, 1, 1),
        period_end=date(2024, 12, 31),
        date_column="date",
        sensor_columns=[SensorColumnMetadata("NOx", "NOx", "mg/Nm3")],
    )
    agent_2 = _agent_2_output(
        {
            "pollutant": "NOx",
            "value": 10.0,
            "unit": "mg/Nm3",
            "period": "2024",
            "aggregation": "annual_mean",
            "reported_limit": 100.0,
            "source_document": "emission_report",
            "source_page": 2,
            "source_text": "NOx result",
        }
    )

    result = compare_emissions_to_sensors(
        agent_2,
        aggregate,
        sensor_source_key="sensors/log.csv",
        emission_source_key="reports/emissions.pdf",
    )[0]

    assert result.review_reasons == ()
    assert result.inconsistency is not None
    assert result.inconsistency.type == "value_mismatch"
    assert result.inconsistency.declared == 10.0
    assert result.inconsistency.measured == 9.0
    assert result.inconsistency.is_indicative is False
    assert result.inconsistency.severity is None
    assert result.inconsistency.declared_evidence.source_key == "reports/emissions.pdf"
    assert result.inconsistency.measured_evidence.source_key == "sensors/log.csv"


def test_partial_coverage_difference_is_indicative_and_unit_mismatch_is_not_compared():
    data = CSVData(
        headers=("date", "NOx"),
        rows=(_record(2, "2024-01-01", "9"),),
    )
    aggregate = aggregate_sensor_readings(
        data,
        period_start=date(2024, 1, 1),
        period_end=date(2024, 12, 31),
        date_column="date",
        sensor_columns=[SensorColumnMetadata("NOx", "NOx", "mg/Nm3")],
    )
    agent_2 = _agent_2_output(
        {
            "pollutant": "NOx",
            "value": 10.0,
            "unit": "mg/Nm3",
            "period": "2024",
            "aggregation": "annual_mean",
        }
    )

    partial_result = compare_emissions_to_sensors(
        agent_2,
        aggregate,
        sensor_source_key="sensors/log.csv",
    )[0]
    assert partial_result.inconsistency is not None
    assert partial_result.inconsistency.measured == 9.0
    assert partial_result.inconsistency.is_indicative is True
    assert any("indicative only" in reason for reason in partial_result.review_reasons)

    complete_aggregate = aggregate_sensor_readings(
        _full_year_data("9"),
        period_start=date(2024, 1, 1),
        period_end=date(2024, 12, 31),
        date_column="date",
        sensor_columns=[SensorColumnMetadata("NOx", "NOx", None)],
    )
    missing_unit_result = compare_emissions_to_sensors(
        agent_2,
        complete_aggregate,
        sensor_source_key="sensors/log.csv",
    )[0]
    assert missing_unit_result.inconsistency is None
    assert any("Unit metadata is missing" in reason for reason in missing_unit_result.review_reasons)

    different_unit_aggregate = aggregate_sensor_readings(
        _full_year_data("9"),
        period_start=date(2024, 1, 1),
        period_end=date(2024, 12, 31),
        date_column="date",
        sensor_columns=[SensorColumnMetadata("NOx", "NOx", "µg/Nm3")],
    )
    different_unit_result = compare_emissions_to_sensors(
        agent_2,
        different_unit_aggregate,
        sensor_source_key="sensors/log.csv",
    )[0]
    assert different_unit_aggregate[0].unit == "µg/Nm3"
    assert different_unit_result.inconsistency is None
    assert any("no conversion was applied" in reason for reason in different_unit_result.review_reasons)


def test_unsupported_emission_aggregation_is_not_compared():
    aggregate = aggregate_sensor_readings(
        _full_year_data("9"),
        period_start=date(2024, 1, 1),
        period_end=date(2024, 12, 31),
        date_column="date",
        sensor_columns=[SensorColumnMetadata("NOx", "NOx", "mg/Nm3")],
    )
    agent_2 = _agent_2_output(
        {
            "pollutant": "NOx",
            "value": 10.0,
            "unit": "mg/Nm3",
            "period": "2024",
            "aggregation": "daily_mean",
        }
    )

    result = compare_emissions_to_sensors(
        agent_2,
        aggregate,
        sensor_source_key="sensors/log.csv",
    )[0]

    assert result.inconsistency is None
    assert any("aggregation" in reason for reason in result.review_reasons)
