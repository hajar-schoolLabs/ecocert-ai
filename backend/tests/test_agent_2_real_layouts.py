"""Agent 2 on the layouts of real permit reports.

The lines are copied from the public annual reports of Padeswood Cement Works
(Hanson Cement, permit EPR/BL1096IB), as pdfplumber returns them. The PDFs
are in test_data/real/padeswood_cement_works/ (see test_data/real/README.md).
"""
from app.agents.agent_2_emission import (
    _from_limit_mean_rows, _from_pollutant_blocks, _identification, extract_emission_report,
)

REPORT_2020 = [
    (3, "2.1.2. A8"),
    (3, "Table 2.2 provides a summary of performance of this emission point based on the monitoring"),
    (3, "data collected during 2020."),
    (3, "Permit Description Daily Average Limit Annual Standard deviation"),
    (3, "Reference (mg/m3) Mean"),
    (3, "(mg/m3)"),
    (3, "A8 Particulates 10 1 1.0"),
    (3, "A8 SOx 200 15 6.7"),
    (3, "A8 NOx 450 363 37.6"),
    (3, "A8 HCl 10 2 1.1"),
    (3, "Table 2.2 Summary of emissions for air monitoring point A8 for 2020."),
]

REPORT_2015 = [
    (16, "A6 Oxides of nitrogen."),
    (16, "Pollutant: Oxides of nitrogen"),
    (16, "Annual Summary Month Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec"),
    (16, "Daily mean ELV 500 500 500 500 500 500 500 500 500 500 500 500"),
    (16, "Daily meanAnnual daily maximum 704 Monthly daily maximum 543 460 668 480"),
    (16, "Annual daily mean 428 Monthly daily mean 436 424 450 426 430 419 447 451"),
    (16, "Pollutant: VOC's as total organic carbon"),
    (16, "Daily mean ELV 50 50 50 50 50 50 50 50 50 50 50 50"),
    (16, "Annual daily mean 12.6 Monthly daily mean 11 11 13 17 15 13 13 11 11 11 13"),
]


def by_code(emissions):
    return {e.pollutant: e for e in emissions}


def test_limit_then_mean_rows_take_the_mean_as_the_value():
    found = by_code(_from_limit_mean_rows(REPORT_2020, None, 2020))

    assert (found["NOx"].value, found["NOx"].reported_limit) == (363.0, 450.0)
    assert (found["SO2"].value, found["SO2"].reported_limit) == (15.0, 200.0)  # SOx, as SO2
    assert (found["PM"].value, found["PM"].reported_limit) == (1.0, 10.0)      # Particulates
    assert found["HCl"].category == "additional"
    assert found["NOx"].unit == "mg/m3" and found["NOx"].aggregation == "annual_mean"
    assert found["NOx"].source_page == 3 and found["NOx"].source_text == "A8 NOx 450 363 37.6"


def test_mean_then_limit_rows_are_read_in_that_order():
    lines = [(1, "Pollutant Annual mean (mg/Nm3) Limit (mg/Nm3)"), (1, "NOx 410 500")]

    found = by_code(_from_limit_mean_rows(lines, None, 2024))

    assert (found["NOx"].value, found["NOx"].reported_limit) == (410.0, 500.0)


def test_pollutant_blocks_give_the_annual_mean_and_the_limit():
    found = by_code(_from_pollutant_blocks(REPORT_2015, "mg/Nm3", 2015))

    assert (found["NOx"].value, found["NOx"].reported_limit) == (428.0, 500.0)
    assert (found["TOC"].value, found["TOC"].reported_limit) == (12.6, 50.0)
    assert found["NOx"].unit == "mg/Nm3"


def test_the_year_is_found_in_the_text():
    _, year = _identification([], [(1, "Annual Report as per Condition 4.2.2 Permit EPR/BL1096IB/V016"),
                                   (1, "1. Introduction")] + REPORT_2020)
    assert year == 2020


def test_a_whole_report_written_like_padeswood_2020_is_ok(tmp_path):
    path = tmp_path / "report.csv"  # read_document needs a file: one line per CSV row
    path.write_text("\n".join(f'"{text}",""' for _, text in REPORT_2020), encoding="utf-8")

    report = extract_emission_report(path)

    assert report.status == "OK"
    assert report.by_pollutant()["NOx"].value == 363.0
