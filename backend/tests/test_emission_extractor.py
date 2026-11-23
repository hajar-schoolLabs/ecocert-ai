"""Tests de l'agent 2 : extraction des émissions (PDF réel d'Atlas Cement + variantes générées)."""
from pathlib import Path

import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.agents.agent_2_emission import extract_emission_report, find_unit, parse_number
from app.agents.output_schemas.agent_2_schema import EmissionReport

SAMPLE = Path(__file__).parent / "fixtures" / "atlas_cement_emission_report.pdf"


def make_pdf(path, lines):
    c = canvas.Canvas(str(path), pagesize=A4)
    y = 800
    for line in lines:
        c.drawString(50, y, line)
        y -= 20
    c.save()
    return path


def make_csv(path, rows, sep=";"):
    header = ["Polluant", "Valeur déclarée", "Seuil"]
    path.write_text("\n".join(sep.join(r) for r in [header] + rows), encoding="utf-8")
    return path


# ---------- rapport réel ----------
def test_real_atlas_report():
    r = extract_emission_report(SAMPLE, factory_id=10)
    assert r.status == "OK" and r.warnings == [] and r.factory_id == 10
    assert r.factory_name == "Atlas Cement Co."
    assert r.reporting_period.start.isoformat() == "2024-01-01" and r.reporting_period.end.isoformat() == "2024-12-31"
    by = r.by_pollutant()
    assert {k: v.value for k, v in by.items()} == {"NOx": 450.0, "SO2": 280.0, "PM": 22.0}
    nox = by["NOx"]
    assert nox.unit == "mg/Nm3" and nox.aggregation == "annual_mean" and nox.reported_limit == 600.0
    assert nox.source_page == 1 and "450" in nox.source_text and nox.category == "main"
    assert nox.period == "2024" and nox.source_document == "emission_report" and nox.needs_review is False
    assert r.values() == {"NOx": 450.0, "SO2": 280.0, "PM": 22.0}


def test_json_roundtrip():
    r = extract_emission_report(SAMPLE)
    assert EmissionReport.model_validate(r.model_dump(mode="json")) == r


# ---------- CSV : CO2, autres polluants, nombres à la française ----------
def test_csv_with_co2_and_extras(tmp_path):
    path = make_csv(tmp_path / "r.csv", [
        ["NOx", "455,5 mg/Nm³", "600"],
        ["Dioxyde de soufre", "290 mg/Nm³", "400"],
        ["Poussières", "30 mg/Nm³", "100"],
        ["CO₂", "1 250 000 t/an", ""],
        ["HCl", "4,2 mg/Nm³", "10"],
        ["Débit des gaz", "172000 Nm³/h", ""],
    ])
    r = extract_emission_report(path)
    by = r.by_pollutant()
    assert r.status == "OK" and r.reporting_period is None
    assert by["NOx"].value == 455.5 and by["SO2"].value == 290.0 and by["PM"].value == 30.0
    assert by["CO2"].value == 1250000.0 and by["CO2"].unit == "t/an" and by["CO2"].category == "main"
    assert by["HCl"].category == "additional" and by["HCl"].value == 4.2
    assert [o.name for o in r.other_values] == ["Débit des gaz"]  # polluant inconnu -> other_values


def test_missing_pollutant_gives_partial(tmp_path):
    r = extract_emission_report(make_csv(tmp_path / "r.csv", [["NOx", "450 mg/Nm³", "600"], ["SO2", "280 mg/Nm³", "400"]]))
    assert r.status == "PARTIAL" and "PM not found in the report." in r.warnings
    pm = r.by_pollutant()["PM"]  # règle d'équipe : null + needs_review, jamais 0
    assert pm.value is None and pm.needs_review is True and pm.unit is None
    assert r.values() == {"NOx": 450.0, "SO2": 280.0, "PM": None}


# ---------- texte libre (sans tableau) ----------
def test_free_text_pdf(tmp_path):
    path = make_pdf(tmp_path / "t.pdf", [
        "Annual emission report 2024", "Average annual values:",
        "NOx : 450 mg/Nm3", "SO2 : 280 mg/Nm3", "PM : 22 mg/Nm3",
    ])
    r = extract_emission_report(path)
    assert r.status == "OK" and r.by_pollutant()["NOx"].value == 450.0
    assert r.by_pollutant()["NOx"].confidence < 0.95  # moins fiable qu'un tableau
    assert r.reporting_period.start.year == 2024 and r.by_pollutant()["PM"].aggregation == "annual_mean"


def test_no_unit_defaults_to_mg_nm3_and_needs_review(tmp_path):
    path = make_pdf(tmp_path / "u.pdf", ["Rapport 2024", "NOx : 450", "SO2 : 280", "PM : 22"])
    r = extract_emission_report(path)
    nox = r.by_pollutant()["NOx"]
    assert nox.unit == "mg/Nm3" and nox.needs_review is True
    assert any("no unit" in w for w in r.warnings)


# ---------- échecs propres ----------
def test_no_text_pdf_is_failed(tmp_path):
    path = tmp_path / "blank.pdf"
    c = canvas.Canvas(str(path)); c.showPage(); c.save()
    r = extract_emission_report(path)
    assert r.status == "FAILED" and any("No text" in w for w in r.warnings)
    assert all(e.value is None and e.needs_review for e in r.emissions)


def test_unsupported_extension(tmp_path):
    p = tmp_path / "r.txt"; p.write_text("NOx : 450")
    with pytest.raises(ValueError):
        extract_emission_report(p)


@pytest.mark.parametrize("text,expected", [("450", 450.0), ("1 250,5", 1250.5), ("1.250,5", 1250.5),
                                           ("1,250.5", 1250.5), ("12,5 mg", 12.5), ("n/a", None)])
def test_parse_number(text, expected):
    assert parse_number(text) == expected


def test_find_unit():
    assert find_unit("Valeur (mg/Nm³)") == "mg/Nm3" and find_unit("1 200 t/an") == "t/an" and find_unit("450") is None


# ---------- CSV / PDF / aiguillage ----------
FIX = Path(__file__).parent / "fixtures"


def test_docx_is_rejected(tmp_path):
    f = tmp_path / "r.docx"
    f.write_bytes(b"x")
    with pytest.raises(ValueError, match="PDF or CSV"):
        extract_emission_report(f)


# summarize_sensor_logs was replaced by Agent 3's calculation (see run_agent2.summarize_with_agent_3).
# def test_sensor_log_summary_real_file():
#     from app.agents.sensor_summary import summarize_sensor_logs
#     r = summarize_sensor_logs(FIX / "atlas_cement_sensor_logs.csv")
#     assert r.status == "OK" and r.rows == 365
#     assert [s.name for s in r.pollutants] == ["NOx", "SO2", "PM"]
#     assert all(s.count == 365 and s.mean is not None for s in r.pollutants)
#     assert [s.name for s in r.other_columns] == ["temperature", "flow_rate"]
#     assert r.period.start.isoformat() == "2024-01-01" and r.period.end.isoformat() == "2024-12-30"


def test_sensor_log_summary_real_file():
    from app.agents.run_agent2 import summarize_with_agent_3
    r = summarize_with_agent_3(FIX / "atlas_cement_sensor_logs.csv")
    assert r["status"] == "OK"
    assert [p["name"] for p in r["pollutants"]] == ["NOx", "SO2", "PM"]
    assert all(p["mean"] is not None and p["unit"] == "mg/Nm3" for p in r["pollutants"])
    assert r["period"] == {"start": "2024-01-01", "end": "2024-12-30"}


def test_sensor_csv_refused_by_emission_extractor():
    with pytest.raises(ValueError, match="sensor log"):
        extract_emission_report(FIX / "atlas_cement_sensor_logs.csv")


def test_run_agent2_on_the_four_files(tmp_path):
    from app.agents.run_agent2 import run
    out = {p.name: run(p) for p in FIX.iterdir() if p.suffix in (".pdf", ".csv")}
    assert out["atlas_cement_emission_report.pdf"]["status"] == "OK"
    assert out["atlas_cement_sensor_logs.csv"]["kind"] == "sensor_summary"
    for name in ("atlas_cement_permit.pdf", "atlas_cement_inspection_report.pdf"):
        assert out[name]["status"] == "FAILED" and out[name]["emissions"][0]["value"] is None
