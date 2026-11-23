"""Résumé du journal des capteurs (CSV : date, NOx, SO2, PM, temperature, flow_rate...).

Ce n'est pas l'extraction du rapport annuel mais le même agent peut fournir les moyennes mesurées à
l'agent 3 (vérification déclaré vs mesuré). Cellule vide ou illisible = ignorée (jamais comptée comme 0).
"""
# import csv
# import io
# import statistics
# from datetime import date
# from pathlib import Path
#
# from app.agents.output_schemas.agent_2_schema import MAIN_POLLUTANTS, Period, SensorStat, SensorSummary
from app.agents.output_schemas.agent_2_schema import MAIN_POLLUTANTS  # is_sensor_log still uses it

DATE_NAMES = {"date", "datetime", "timestamp", "jour", "time"}


def is_sensor_log(header: list[str]) -> bool:
    names = {h.strip().lower() for h in header}
    return bool(names & DATE_NAMES) and any(p.lower() in names for p in MAIN_POLLUTANTS)


# _number and summarize_sensor_logs were a second calculation of the sensor means.
# Agent 3 (agent_3_checks.aggregate_sensor_readings) is used instead: it keeps the report
# period, one reading per day and the coverage. Kept for reference:
# def _number(text: str) -> float | None:
#     try:
#         value = float(text.strip().replace(",", "."))
#     except ValueError:
#         return None
#     return value if value == value and value >= 0 else None  # NaN et négatifs écartés
#
#
# def summarize_sensor_logs(path: str | Path) -> SensorSummary:
#     raw = Path(path).read_bytes().decode("utf-8-sig", errors="replace")
#     try:
#         dialect = csv.Sniffer().sniff(raw[:2048], delimiters=",;\t|")
#     except csv.Error:
#         dialect = csv.excel
#     reader = csv.DictReader(io.StringIO(raw), dialect=dialect)
#     fields = [f.strip() for f in (reader.fieldnames or [])]
#     rows = [{(k or "").strip(): (v or "") for k, v in r.items()} for r in reader]
#     warnings: list[str] = []
#     if not rows or not is_sensor_log(fields):
#         return SensorSummary(status="FAILED", rows=len(rows), warnings=["Not a sensor log: expected a date column and NOx/SO2/PM columns."])
#
#     date_col = next(f for f in fields if f.lower() in DATE_NAMES)
#     dates = []
#     for r in rows:
#         try:
#             dates.append(date.fromisoformat(r[date_col].strip()[:10]))
#         except ValueError:
#             pass
#     stats: dict[str, SensorStat] = {}
#     for col in (f for f in fields if f != date_col):
#         values = [v for v in (_number(r[col]) for r in rows) if v is not None]
#         stats[col] = SensorStat(
#             name=col, count=len(values), missing=len(rows) - len(values),
#             mean=round(statistics.fmean(values), 2) if values else None,
#             min=min(values) if values else None, max=max(values) if values else None)
#     pollutants = []
#     for p in MAIN_POLLUTANTS:
#         col = next((c for c in stats if c.lower() == p.lower()), None)
#         if col is None:
#             warnings.append(f"{p} column not found in the sensor log.")
#             pollutants.append(SensorStat(name=p, count=0, missing=len(rows)))  # null, jamais 0
#         else:
#             pollutants.append(stats.pop(col))
#             if pollutants[-1].missing:
#                 warnings.append(f"{p}: {pollutants[-1].missing} missing/invalid value(s) ignored.")
#     status = "FAILED" if all(s.count == 0 for s in pollutants) else ("PARTIAL" if any(s.count == 0 for s in pollutants) else "OK")
#     return SensorSummary(status=status, rows=len(rows),
#                          period=Period(start=min(dates), end=max(dates)) if dates else None,
#                          pollutants=pollutants, other_columns=list(stats.values()), warnings=warnings)
