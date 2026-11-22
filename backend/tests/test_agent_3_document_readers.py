import csv

import pytest

from app.agents import document_readers


def test_read_sensor_csv_preserves_raw_cells_and_row_numbers(tmp_path):
    source = tmp_path / "sensors.csv"
    source.write_text(
        "date,NOx,unit\n2024-01-01,0,mg/Nm3\n2024-01-02,,\n2024-01-03,7,mg/Nm3,extra\n",
        encoding="utf-8",
    )

    result = document_readers.read_sensor_csv(source)

    assert result.headers == ("date", "NOx", "unit")
    assert result.rows[0].row_number == 2
    assert result.rows[0].values["NOx"] == "0"
    assert result.rows[1].values["NOx"] == ""
    assert result.rows[2].extra_values == ("extra",)


def test_read_sensor_csv_preserves_missing_cells_as_null(tmp_path):
    source = tmp_path / "sensors.csv"
    source.write_text("date,NOx,PM\n2024-01-01,12\n", encoding="utf-8")

    result = document_readers.read_sensor_csv(source)

    assert result.rows[0].values == {
        "date": "2024-01-01",
        "NOx": "12",
        "PM": None,
    }


@pytest.mark.parametrize(
    "content",
    ["", "date,,NOx\n", "date,NOx,NOx\n"],
)
def test_read_sensor_csv_rejects_missing_or_ambiguous_headers(tmp_path, content):
    source = tmp_path / "sensors.csv"
    source.write_text(content, encoding="utf-8")

    with pytest.raises(ValueError):
        document_readers.read_sensor_csv(source)


def test_read_sensor_csv_surfaces_malformed_csv(tmp_path):
    source = tmp_path / "sensors.csv"
    source.write_text('date,reading\n2024-01-01,"unterminated\n', encoding="utf-8")

    with pytest.raises(csv.Error):
        document_readers.read_sensor_csv(source)


def test_read_pdf_pages_keeps_page_numbers_and_empty_pages(monkeypatch, tmp_path):
    class FakePage:
        def __init__(self, text):
            self.text = text

        def extract_text(self):
            return self.text

    class FakePDF:
        pages = [FakePage("Permit details"), FakePage(None)]

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            return False

    opened_paths = []

    def fake_open(path):
        opened_paths.append(path)
        return FakePDF()

    monkeypatch.setattr(document_readers.pdfplumber, "open", fake_open)
    source = tmp_path / "permit.pdf"

    result = document_readers.read_pdf_pages(source)

    assert opened_paths == [str(source)]
    assert [(page.page_number, page.text) for page in result] == [
        (1, "Permit details"),
        (2, ""),
    ]
