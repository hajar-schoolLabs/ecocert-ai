"""Agent 2 -- extraction des émissions déclarées dans le rapport annuel de l'usine (PDF ou CSV).

Étapes : lecture du document (tableaux + texte) -> extraction par règles -> validation Pydantic.
Aucune valeur n'est inventée : un polluant principal absent (NOx, SO2, PM) est renvoyé avec value=null
et needs_review=true, jamais 0 (règle de la doc d'équipe).
Pas de LLM ici : un repli Ollama pour les rapports en texte libre reste à ajouter (voir README).

    from app.agents.emission_extractor import extract_emission_report
    report = extract_emission_report("rapport.pdf", factory_id=10)   # -> EmissionReport
    report.model_dump(mode="json")                       # -> JSON pour les agents 3 et 4
"""
import csv
import io
import re
import unicodedata
from datetime import date
from pathlib import Path

from app.agents.output_schemas.agent_2_schema import MAIN_POLLUTANTS, Emission, EmissionReport, OtherValue, Period

# code -> (catégorie, alias normalisés)  ; _norm() supprime accents, indices (₂->2) et ponctuation
POLLUTANTS = {
    "NOx": ("main", ["nox", "no2", "oxydes d azote", "oxyde d azote", "nitrogen oxides"]),
    "SO2": ("main", ["so2", "dioxyde de soufre", "sulfur dioxide", "sulphur dioxide"]),
    "PM": ("main", ["pm", "poussieres", "poussiere", "particules", "matieres particulaires", "particulate matter", "dust", "tsp"]),
    "CO2": ("main", ["co2", "dioxyde de carbone", "carbon dioxide"]),
    "HCl": ("additional", ["hcl", "chlorure d hydrogene", "hydrogen chloride"]),
    "HF": ("additional", ["hf", "fluorure d hydrogene", "hydrogen fluoride"]),
    "TOC": ("additional", ["toc", "cot", "carbone organique total", "total organic carbon"]),
    "Hg": ("additional", ["hg", "mercure", "mercury"]),
    "CO": ("additional", ["co", "monoxyde de carbone", "carbon monoxide"]),
    "NH3": ("additional", ["nh3", "ammoniac", "ammonia"]),
}
ALIAS = {alias: code for code, (_, aliases) in POLLUTANTS.items() for alias in aliases}

DEFAULT_UNIT = "mg/Nm3"  # règle d'équipe : mg/Nm3 par défaut si le rapport n'écrit aucune unité
NUMBER = r"[-+]?\d[\d\s .,]*"
UNIT_RE = re.compile(r"(?:mg|µg|ug|g|kg|t|tonnes?|tons?)\s*/\s*(?:Nm3|m3|an|year|yr|h)", re.I)
AGGREGATION_HINTS = [
    ("annual_mean", ["moyenne annuelle", "moyennes annuelles", "annual mean", "annual average", "average annual", "yearly average", "moyenne sur l annee"]),
    ("annual_total", ["total annuel", "totaux annuels", "annual total", "emissions annuelles totales"]),
    ("max", ["maximum", "valeur maximale", "peak"]),
]


# --------------------------------------------------------------------------
# Outils de normalisation
# --------------------------------------------------------------------------
def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", text)).strip()


def parse_number(text: str) -> float | None:
    """'450' -> 450.0 ; '1 250,5' -> 1250.5 ; '1.250,5' -> 1250.5 ; '1,250.5' -> 1250.5"""
    match = re.search(NUMBER, str(text or ""))
    if not match:
        return None
    raw = re.sub(r"[\s ]", "", match.group(0)).rstrip(".,")
    if "," in raw and "." in raw:
        decimal = "," if raw.rfind(",") > raw.rfind(".") else "."
        raw = raw.replace("." if decimal == "," else ",", "").replace(decimal, ".")
    elif "," in raw:
        raw = raw.replace(",", ".")
    try:
        return float(raw)
    except ValueError:
        return None


def find_unit(text: str) -> str | None:
    """'(mg/Nm³)' -> 'mg/Nm3' ; 't/an' -> 't/an'"""
    m = UNIT_RE.search(unicodedata.normalize("NFKD", str(text or "")))
    if not m:
        return None
    unit = re.sub(r"\s+", "", m.group(0))
    return unit.replace("nm3", "Nm3").replace("NM3", "Nm3") if "nm3" in unit.lower() else unit


def detect_aggregation(text: str) -> str:
    low = unicodedata.normalize("NFKD", text).lower()
    for name, hints in AGGREGATION_HINTS:
        if any(h in low for h in hints):
            return name
    return "unknown"


def year_period(year: int) -> Period:
    return Period(start=date(year, 1, 1), end=date(year, 12, 31))


# --------------------------------------------------------------------------
# Lecture du document : tableaux + lignes de texte, avec le numéro de page
# --------------------------------------------------------------------------
def read_document(path: Path) -> tuple[list[tuple[int | None, list[list[str]]]], list[tuple[int | None, str]], list[str]]:
    """Renvoie (tables, lignes, avertissements). tables = [(page, lignes_du_tableau)]."""
    ext = path.suffix.lower()
    tables, lines, warnings = [], [], []
    if ext == ".pdf":
        import pdfplumber

        with pdfplumber.open(path) as pdf:
            for number, page in enumerate(pdf.pages, start=1):
                for table in page.extract_tables():
                    tables.append((number, [[(c or "").strip() for c in row] for row in table]))
                for line in (page.extract_text() or "").splitlines():
                    if line.strip():
                        lines.append((number, line.strip()))
        if not lines:
            warnings.append("No text found in the PDF (scanned document? OCR is not supported).")
    elif ext == ".csv":
        raw = path.read_bytes().decode("utf-8-sig", errors="replace")
        try:
            dialect = csv.Sniffer().sniff(raw[:2048], delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        rows = [[c.strip() for c in row] for row in csv.reader(io.StringIO(raw), dialect) if any(c.strip() for c in row)]
        if rows:
            tables.append((None, rows))
            lines = [(None, " ".join(c for c in row if c)) for row in rows]
        else:
            warnings.append("The CSV file is empty.")
    else:
        raise ValueError(f"Unsupported file type '{ext}': PDF or CSV required")
    return tables, lines, warnings


# --------------------------------------------------------------------------
# Extraction
# --------------------------------------------------------------------------
def _column(header: list[str], *hints: str) -> int | None:
    for index, cell in enumerate(header):
        if any(h in _norm(cell) for h in hints):
            return index
    return None


def _from_emission_tables(tables, global_unit, aggregation, period, year):
    emissions, others = [], []
    for page, rows in tables:
        if not rows:
            continue
        header = rows[0]
        name_col = _column(header, "polluant", "pollutant", "parametre", "parameter", "substance")
        value_col = _column(header, "valeur", "value", "declar", "mesur", "measured")
        if name_col is None or value_col is None:
            continue
        limit_col = _column(header, "seuil", "limite", "limit", "threshold")
        unit = find_unit(header[value_col]) or global_unit
        for row in rows[1:]:
            if len(row) <= max(name_col, value_col) or not row[name_col]:
                continue
            value = parse_number(row[value_col])
            if value is None:
                continue
            row_unit = find_unit(row[value_col]) or unit
            source = " | ".join(c for c in row if c)
            code = ALIAS.get(_norm(row[name_col]))
            if code is None:
                others.append(OtherValue(name=row[name_col], value=value, unit=row_unit,
                                         source_page=page, source_text=source))
                continue
            limit = parse_number(row[limit_col]) if limit_col is not None and limit_col < len(row) else None
            emissions.append(Emission(
                pollutant=code, category=POLLUTANTS[code][0], value=value, unit=row_unit or DEFAULT_UNIT,
                period=str(year) if year else None, aggregation=aggregation, reported_limit=limit,
                source_page=page, source_text=source, confidence=0.95 if row_unit else 0.8,
                needs_review=row_unit is None))
    return emissions, others


def _from_text_lines(lines, global_unit, aggregation, period, year):
    """Repli : lignes du type « NOx : 450 mg/Nm³ »."""
    emissions, seen = [], set()
    pattern = re.compile(rf"^\s*([A-Za-zÀ-ÿ0-9₂ '’\-]+?)\s*[:=]\s*({NUMBER})\s*(.*)$")
    for page, line in lines:
        m = pattern.match(line)
        if not m:
            continue
        code = ALIAS.get(_norm(m.group(1)))
        value = parse_number(m.group(2))
        if code is None or value is None or code in seen:
            continue
        seen.add(code)
        unit = find_unit(m.group(3)) or global_unit
        emissions.append(Emission(
            pollutant=code, category=POLLUTANTS[code][0], value=value, unit=unit or DEFAULT_UNIT,
            period=str(year) if year else None, aggregation=aggregation, source_page=page,
            source_text=line, confidence=0.7, needs_review=unit is None))
    return emissions


def _identification(tables, lines):
    """Nom de l'usine et année de reporting (tableau clé/valeur, sinon texte)."""
    factory, year = None, None
    for _, rows in tables:
        for row in rows:
            if len(row) < 2:
                continue
            key = _norm(row[0])
            if factory is None and key in ("nom de l usine", "usine", "factory name", "factory", "raison sociale", "installation"):
                factory = row[1] or None
            if year is None and key in ("annee de reporting", "annee", "reporting year", "year", "periode de reporting"):
                m = re.search(r"(19|20)\d{2}", row[1])
                year = int(m.group(0)) if m else None
    if year is None:
        head = " ".join(t for _, t in lines[:4])
        m = re.search(r"(?:20|19)\d{2}", head)
        year = int(m.group(0)) if m else None
    return factory, year


from app.agents.sensor_summary import is_sensor_log  # noqa: E402  (évite une dépendance circulaire)


def extract_emission_report(path: str | Path, factory_id: int | None = None) -> EmissionReport:
    path = Path(path)
    tables, lines, warnings = read_document(path)
    if path.suffix.lower() == ".csv" and tables and is_sensor_log(tables[0][1][0]):
        raise ValueError("This CSV looks like a sensor log (date + one column per pollutant): "
                         "use summarize_sensor_logs() from app.agents.sensor_summary instead")
    full_text = " ".join(t for _, t in lines)
    factory, year = _identification(tables, lines)
    period = year_period(year) if year else None
    if period is None:
        warnings.append("Reporting year not found.")
    aggregation = detect_aggregation(full_text)
    global_unit = find_unit(full_text)

    emissions, others = _from_emission_tables(tables, global_unit, aggregation, period, year)
    if not emissions:
        emissions = _from_text_lines(lines, global_unit, aggregation, period, year)

    for e in emissions:
        if e.needs_review:
            warnings.append(f"{e.pollutant}: no unit in the report, {DEFAULT_UNIT} assumed.")
    found = {e.pollutant for e in emissions}
    missing = [p for p in MAIN_POLLUTANTS if p not in found]
    for p in missing:  # valeur absente : null + needs_review, jamais 0
        warnings.append(f"{p} not found in the report.")
        emissions.append(Emission(pollutant=p, category="main", value=None, unit=None,
                                  period=str(year) if year else None, confidence=0.0, needs_review=True))
    if len(missing) == len(MAIN_POLLUTANTS):
        status = "FAILED"
    else:
        status = "PARTIAL" if missing else "OK"

    return EmissionReport(
        status=status, factory_id=factory_id, factory_name=factory, reporting_period=period,
        emissions=emissions, other_values=others, warnings=warnings,
    )
