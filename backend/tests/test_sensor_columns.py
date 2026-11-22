"""Tests for the detection of the sensor CSV columns given to Agent 3."""
from pathlib import Path

from app.services.sensor_columns import detect_sensor_columns, read_csv_headers

FIXTURES = Path(__file__).parent / "fixtures"


def as_tuples(columns):
    return [(c.pollutant, c.column, c.unit) for c in columns]


def test_team_csv_format():
    headers = read_csv_headers(FIXTURES / "atlas_cement_sensor_logs.csv")

    date_column, columns = detect_sensor_columns(headers)

    assert date_column == "date"
    assert as_tuples(columns) == [
        ("NOx", "NOx", "mg/Nm3"), ("SO2", "SO2", "mg/Nm3"), ("PM", "PM", "mg/Nm3"),
    ]


def test_units_written_in_the_header_are_kept():
    _, columns = detect_sensor_columns(["Timestamp", "NOx (mg/Nm3)", "so2 [ppm]", "Dust_mg_Nm3"])

    assert as_tuples(columns) == [
        ("NOx", "NOx (mg/Nm3)", "mg/Nm3"), ("SO2", "so2 [ppm]", "ppm"),
        ("PM", "Dust_mg_Nm3", "mg/Nm3"),
    ]


def test_other_columns_are_ignored_and_a_missing_date_gives_none():
    date_column, columns = detect_sensor_columns(["temperature", "flow_rate", "NOx", "NOx"])

    assert date_column is None
    assert as_tuples(columns) == [("NOx", "NOx", "mg/Nm3")]


def test_semicolon_separator(tmp_path):
    path = tmp_path / "sensors.csv"
    path.write_text("date;NOx;PM\n2024-01-01;400;20\n", encoding="utf-8")

    assert read_csv_headers(path) == ["date", "NOx", "PM"]
