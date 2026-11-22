"""Find the date column and the pollutant columns of a sensor CSV, for Agent 3.

Agent 3 needs to know which column holds the date and which columns hold NOx,
SO2 and PM, with their unit. Without this, it skips the sensor comparison.

Accepted headers (case does not matter):
- date: "date", "day", "timestamp", "datetime"
- pollutants: "NOx", "SO2", "PM" (also "dust", "PM10", "PM2.5" for PM),
  with an optional unit: "NOx (mg/Nm3)", "NOx [mg/Nm3]", "NOx_mg_Nm3"
A column without a unit gets mg/Nm3, the team default (same rule as Agent 2).
"""
import re
from pathlib import Path

from app.agents.agent_3_checks import SensorColumnMetadata

DEFAULT_UNIT = "mg/Nm3"
DATE_NAMES = {"date", "day", "timestamp", "datetime"}
POLLUTANTS = {
    "nox": "NOx",
    "so2": "SO2",
    "pm": "PM",
    "pm10": "PM",
    "pm25": "PM",
    "dust": "PM",
}
UNIT_IN_HEADER = re.compile(r"^(?P<name>[^(\[_]+?)\s*(?:[(\[](?P<unit>[^)\]]+)[)\]]|_(?P<suffix>.+))?$")


def _key(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _parse_header(header: str) -> tuple[str, str | None]:
    match = UNIT_IN_HEADER.match(header.strip())
    if not match:
        return header.strip(), None
    unit = match.group("unit") or match.group("suffix")
    if unit and match.group("suffix"):
        unit = unit.replace("_", "/", 1).replace("_", "")  # mg_Nm3 -> mg/Nm3
    return match.group("name").strip(), unit.strip() if unit else None


def detect_sensor_columns(headers: list[str]) -> tuple[str | None, list[SensorColumnMetadata]]:
    """Return (date column, pollutant columns). The date column is None when none is found."""
    date_column = next((h for h in headers if _key(h) in DATE_NAMES), None)
    columns: list[SensorColumnMetadata] = []
    seen: set[str] = set()
    for header in headers:
        name, unit = _parse_header(header)
        pollutant = POLLUTANTS.get(_key(name))
        if pollutant is None or pollutant in seen:
            continue
        seen.add(pollutant)
        columns.append(SensorColumnMetadata(pollutant=pollutant, column=header,
                                            unit=unit or DEFAULT_UNIT))
    return date_column, columns


def read_csv_headers(path: Path) -> list[str]:
    """First line of the CSV, split on "," or ";"."""
    with path.open(encoding="utf-8-sig", errors="replace") as file:
        first = file.readline().strip()
    separator = ";" if first.count(";") > first.count(",") else ","
    return [cell.strip().strip('"') for cell in first.split(separator) if cell.strip()]
