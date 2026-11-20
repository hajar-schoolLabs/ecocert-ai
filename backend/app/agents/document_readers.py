"""Low-level readers for Agent 3 source documents."""

import csv
from dataclasses import dataclass
from pathlib import Path

import pdfplumber


@dataclass(frozen=True)
class PDFPageText:
    page_number: int
    text: str


@dataclass(frozen=True)
class CSVRecord:
    row_number: int
    values: dict[str, str | None]
    extra_values: tuple[str, ...]


@dataclass(frozen=True)
class CSVData:
    headers: tuple[str, ...]
    rows: tuple[CSVRecord, ...]


def read_pdf_pages(path: str | Path) -> list[PDFPageText]:
    """Extract text per page so later facts can retain their page references."""
    with pdfplumber.open(str(path)) as pdf:
        return [
            PDFPageText(page_number=index, text=page.extract_text() or "")
            for index, page in enumerate(pdf.pages, start=1)
        ]


def read_sensor_csv(path: str | Path) -> CSVData:
    """Read CSV cells as text without inferring units or converting values."""
    with open(path, encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source, strict=True)
        raw_headers = next(reader, None)
        if not raw_headers:
            raise ValueError("Sensor CSV must contain a header row")

        headers = tuple(header.strip() for header in raw_headers)
        if any(not header for header in headers):
            raise ValueError("Sensor CSV headers must not be empty")
        if len(set(headers)) != len(headers):
            raise ValueError("Sensor CSV headers must be unique")

        records = []
        for row_number, cells in enumerate(reader, start=2):
            values = {
                header: cells[index] if index < len(cells) else None
                for index, header in enumerate(headers)
            }
            records.append(
                CSVRecord(
                    row_number=row_number,
                    values=values,
                    extra_values=tuple(cells[len(headers) :]),
                )
            )

    return CSVData(headers=headers, rows=tuple(records))
