"""Deterministic sensor aggregation and emission-to-sensor comparisons."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Sequence

from app.agents.document_readers import CSVData, CSVRecord
from app.agents.input_schemas.agent_2_contract import Agent2Emission, Agent2Output
from app.agents.input_schemas.agent_2_contract import ReportingPeriod
from app.agents.output_schemas.agent_3_schema import (
    EvidenceReference,
    InconsistencyFinding,
    SensorCoverage,
)


@dataclass(frozen=True)
class SensorColumnMetadata:
    pollutant: str
    column: str
    unit: str | None


@dataclass(frozen=True)
class SensorAggregate:
    pollutant: str
    column: str
    mean: Decimal | None
    unit: str | None
    aggregation: str
    coverage: SensorCoverage
    source_rows: tuple[int, ...]
    review_reasons: tuple[str, ...]


@dataclass(frozen=True)
class EmissionComparison:
    pollutant: str | None
    inconsistency: InconsistencyFinding | None
    review_reasons: tuple[str, ...]


def aggregate_sensor_readings(
    data: CSVData,
    *,
    period_start: date,
    period_end: date,
    date_column: str,
    sensor_columns: Sequence[SensorColumnMetadata],
) -> list[SensorAggregate]:
    """Aggregate one daily-mean reading per date without inferring metadata."""
    if period_start > period_end:
        raise ValueError("sensor period start must not be after end")
    if not date_column or date_column not in data.headers:
        raise ValueError(f"Sensor date column {date_column!r} is missing")
    if not sensor_columns:
        raise ValueError("At least one sensor pollutant column must be specified")

    pollutants = [column.pollutant for column in sensor_columns]
    columns = [column.column for column in sensor_columns]
    if any(not value for value in pollutants + columns):
        raise ValueError("Sensor pollutant names and column names must not be empty")
    if len(set(pollutants)) != len(pollutants):
        raise ValueError("Sensor pollutant metadata must not contain duplicates")
    if len(set(columns)) != len(columns):
        raise ValueError("Sensor column metadata must not contain duplicates")

    records_by_day: dict[date, list[CSVRecord]] = {}
    invalid_date_records = 0
    for record in data.rows:
        raw_date = record.values.get(date_column)
        try:
            reading_date = date.fromisoformat(raw_date.strip()) if raw_date else None
        except ValueError:
            reading_date = None

        if reading_date is None:
            invalid_date_records += 1
        elif period_start <= reading_date <= period_end:
            records_by_day.setdefault(reading_date, []).append(record)

    expected_dates = []
    current_date = period_start
    while current_date <= period_end:
        expected_dates.append(current_date)
        current_date += timedelta(days=1)

    results = []
    for metadata in sensor_columns:
        daily_values = []
        used_dates = []
        source_rows = []
        missing_days = 0
        duplicate_days = 0
        unusable_days = 0

        for expected_date in expected_dates:
            day_records = records_by_day.get(expected_date, [])
            if not day_records:
                missing_days += 1
                continue
            if len(day_records) > 1:
                duplicate_days += 1
                continue

            record = day_records[0]
            raw_value = record.values.get(metadata.column)
            if raw_value is None or not raw_value.strip():
                unusable_days += 1
                continue
            try:
                value = Decimal(raw_value.strip())
            except InvalidOperation:
                unusable_days += 1
                continue
            if not value.is_finite():
                unusable_days += 1
                continue

            daily_values.append(value)
            used_dates.append(expected_date)
            source_rows.append(record.row_number)

        available_days = len(daily_values)
        expected_days = len(expected_dates)
        mean = (
            sum(daily_values, start=Decimal(0)) / Decimal(available_days)
            if available_days
            else None
        )
        coverage_complete = (
            available_days == expected_days
            and missing_days == 0
            and duplicate_days == 0
            and unusable_days == 0
            and invalid_date_records == 0
        )
        unit = metadata.unit.strip() if metadata.unit and metadata.unit.strip() else None
        coverage = SensorCoverage(
            pollutant=metadata.pollutant,
            period_start=used_dates[0] if used_dates else None,
            period_end=used_dates[-1] if used_dates else None,
            requested_period_start=period_start,
            requested_period_end=period_end,
            mean_value=float(mean) if mean is not None else None,
            unit=unit,
            expected_days=expected_days,
            available_days=available_days,
            missing_days=missing_days,
            duplicate_days=duplicate_days,
            unusable_days=unusable_days,
            invalid_date_records=invalid_date_records,
            coverage_complete=coverage_complete,
        )

        review_reasons = []
        if missing_days:
            review_reasons.append(f"{missing_days} expected sensor day(s) are missing.")
        if duplicate_days:
            review_reasons.append(f"{duplicate_days} sensor day(s) have duplicate records.")
        if unusable_days:
            review_reasons.append(f"{unusable_days} sensor day(s) have unusable values.")
        if invalid_date_records:
            review_reasons.append(
                f"{invalid_date_records} sensor record(s) have missing or invalid dates."
            )
        if unit is None:
            review_reasons.append(
                f"Unit metadata is missing for pollutant {metadata.pollutant}."
            )

        aggregation = (
            "annual_mean"
            if coverage_complete and _is_full_calendar_year(period_start, period_end)
            else "mean_of_available_daily_means"
        )
        results.append(
            SensorAggregate(
                pollutant=metadata.pollutant,
                column=metadata.column,
                mean=mean,
                unit=unit,
                aggregation=aggregation,
                coverage=coverage,
                source_rows=tuple(source_rows),
                review_reasons=tuple(review_reasons),
            )
        )

    return results


def compare_emissions_to_sensors(
    agent_2_output: Agent2Output,
    sensor_aggregates: Sequence[SensorAggregate],
    *,
    sensor_source_key: str,
    emission_source_key: str | None = None,
) -> list[EmissionComparison]:
    """Compare compatible annual values; incomplete sensor coverage stays indicative."""
    if not sensor_source_key:
        raise ValueError("Sensor source key must not be empty")

    period = agent_2_output.reporting_period
    summaries = {aggregate.pollutant: aggregate for aggregate in sensor_aggregates}
    if len(summaries) != len(sensor_aggregates):
        raise ValueError("Sensor aggregates must contain one entry per pollutant")
    comparisons = []

    for emission in agent_2_output.emissions or []:
        reasons = _compatibility_reasons(emission, period, summaries)
        if reasons:
            comparisons.append(
                EmissionComparison(
                    pollutant=emission.pollutant,
                    inconsistency=None,
                    review_reasons=tuple(reasons),
                )
            )
            continue

        if emission.pollutant is None or emission.value is None:
            raise RuntimeError("Compatibility checks accepted incomplete emission data")
        aggregate = summaries.get(emission.pollutant)
        if aggregate is None or aggregate.mean is None:
            raise RuntimeError("Compatibility checks accepted missing sensor data")
        indicative_reasons = list(aggregate.review_reasons)
        if not aggregate.coverage.coverage_complete:
            indicative_reasons.append(
                "Sensor coverage is incomplete; the value difference is indicative only."
            )
        coverage_start = aggregate.coverage.period_start
        coverage_end = aggregate.coverage.period_end
        if coverage_start is None or coverage_end is None:
            raise RuntimeError("Sensor mean has no covered date range")
        declared = Decimal(str(emission.value))
        if declared == aggregate.mean:
            comparisons.append(
                EmissionComparison(
                    pollutant=emission.pollutant,
                    inconsistency=None,
                    review_reasons=tuple(indicative_reasons),
                )
            )
            continue

        declared_evidence = _emission_evidence(emission, emission_source_key)
        comparisons.append(
            EmissionComparison(
                pollutant=emission.pollutant,
                inconsistency=InconsistencyFinding(
                    type="value_mismatch",
                    pollutant=emission.pollutant,
                    declared=emission.value,
                    measured=float(aggregate.mean),
                    is_indicative=not aggregate.coverage.coverage_complete,
                    severity=None,
                    declared_unit=emission.unit,
                    measured_unit=aggregate.unit,
                    declared_period=emission.period,
                    measured_period=(
                        f"{coverage_start.isoformat()}/{coverage_end.isoformat()}"
                    ),
                    declared_aggregation=emission.aggregation,
                    measured_aggregation=aggregate.aggregation,
                    declared_evidence=declared_evidence,
                    measured_evidence=EvidenceReference(
                        source_key=sensor_source_key,
                    ),
                    sensor_coverage=aggregate.coverage,
                    review_reasons=indicative_reasons,
                ),
                review_reasons=tuple(indicative_reasons),
            )
        )

    return comparisons


def _compatibility_reasons(
    emission: Agent2Emission,
    period: ReportingPeriod | None,
    summaries: dict[str, SensorAggregate],
) -> list[str]:
    reasons = []
    if not emission.pollutant:
        return ["Declared pollutant is missing."]

    aggregate = summaries.get(emission.pollutant)
    if aggregate is None:
        return [f"No sensor column is configured for pollutant {emission.pollutant}."]
    if emission.value is None:
        reasons.append(f"Declared value is missing for pollutant {emission.pollutant}.")
    if period is None or period.start is None or period.end is None:
        reasons.append("Reporting period dates are missing or invalid.")
    elif period.start > period.end:
        reasons.append("Reporting period start is after its end.")
    elif (
        not _is_full_calendar_year(period.start, period.end)
        or emission.period != str(period.start.year)
    ):
        reasons.append(
            f"Declared period {emission.period!r} does not match a full calendar year."
        )
    if emission.aggregation != "annual_mean":
        reasons.append(
            f"Declared aggregation {emission.aggregation!r} is not a supported annual mean."
        )
    if emission.unit is None or not emission.unit.strip() or aggregate.unit is None:
        reasons.append(f"Unit metadata is missing for pollutant {emission.pollutant}.")
    elif emission.unit != aggregate.unit:
        reasons.append(
            f"Units differ for pollutant {emission.pollutant}; no conversion was applied."
        )
    if aggregate.mean is None:
        reasons.append(f"No usable sensor mean is available for {emission.pollutant}.")
    return reasons


def _is_full_calendar_year(start: date, end: date) -> bool:
    return (
        start.year == end.year
        and start.month == 1
        and start.day == 1
        and end.month == 12
        and end.day == 31
    )


def _emission_evidence(
    emission: Agent2Emission,
    emission_source_key: str | None,
) -> EvidenceReference | None:
    source_key = emission_source_key or emission.source_document
    if source_key is None and emission.source_page is None and emission.source_text is None:
        return None
    return EvidenceReference(
        source_key=source_key,
        page=emission.source_page,
        quote=emission.source_text,
    )
