"""Lance l'agent 2 sur un fichier ou un dossier et écrit le résultat en JSON.

    python -m app.agents.run_agent2 tests/fixtures/atlas_cement_emission_report.pdf
    python -m app.agents.run_agent2 tests/fixtures                # tous les PDF/CSV du dossier
    python -m app.agents.run_agent2 mon_dossier --out resultats   # un .json par fichier dans resultats/

Aiguillage selon le fichier :
  * PDF / CSV de rapport d'émission (colonnes Polluant, Valeur...) -> EmissionReport
  * CSV journal des capteurs (date, NOx, SO2, PM...)               -> SensorSummary
  * PDF sans aucune émission (permis, inspection) -> status FAILED + avertissement : ce n'est pas le travail de l'agent 2
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

from app.agents.agent_2_emission import extract_emission_report
# from app.agents.sensor_summary import is_sensor_log, summarize_sensor_logs
from app.agents.agent_3_checks import aggregate_sensor_readings
from app.agents.document_readers import read_sensor_csv
from app.agents.sensor_summary import is_sensor_log
from app.services.sensor_columns import detect_sensor_columns


def run(path: Path, factory_id: int | None = None) -> dict:
    if path.suffix.lower() == ".csv":
        head = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()[:1]
        header = head[0].replace(";", ",").split(",") if head else []
        # if is_sensor_log(header):
        #     result = summarize_sensor_logs(path)
        #     return {"file": path.name, "kind": "sensor_summary", **result.model_dump(mode="json")}
        # The sensor means now come from Agent 3's calculation, the one the pipeline uses
        # (one reading per day, coverage of the period, duplicates refused).
        if is_sensor_log(header):
            return {"file": path.name, "kind": "sensor_summary", **summarize_with_agent_3(path)}
    report = extract_emission_report(path, factory_id=factory_id)
    data = {"file": path.name, "kind": "emission_report", **report.model_dump(mode="json")}
    if report.status == "FAILED":
        data["warnings"].append("No emission values found: this file is probably not an emission report "
                                "(permit and inspection reports are handled by the verification agent).")
    return data


def summarize_with_agent_3(path: Path) -> dict:
    """Daily sensor means over the whole file, computed by Agent 3 (agent_3_checks)."""
    data = read_sensor_csv(path)
    date_column, columns = detect_sensor_columns(list(data.headers))
    if date_column is None or not columns:
        return {"status": "FAILED", "warnings": ["Not a sensor log: expected a date column and NOx/SO2/PM columns."]}
    days = []
    for record in data.rows:
        try:
            days.append(date.fromisoformat((record.values.get(date_column) or "")[:10]))
        except ValueError:
            pass
    if not days:
        return {"status": "FAILED", "warnings": ["No valid date in the sensor log."]}
    aggregates = aggregate_sensor_readings(data, period_start=min(days), period_end=max(days),
                                           date_column=date_column, sensor_columns=columns)
    pollutants = [{"name": a.pollutant, "mean": float(a.mean) if a.mean is not None else None,
                   "unit": a.unit, "review_reasons": list(a.review_reasons)} for a in aggregates]
    found = sum(p["mean"] is not None for p in pollutants)
    return {
        "status": "OK" if found == len(pollutants) else ("PARTIAL" if found else "FAILED"),
        "period": {"start": min(days).isoformat(), "end": max(days).isoformat()},
        "pollutants": pollutants,
        "warnings": [reason for p in pollutants for reason in p["review_reasons"]],
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", type=Path, help="fichier .pdf/.csv ou dossier")
    ap.add_argument("--out", type=Path, help="dossier de sortie : un .json par fichier (sinon affichage)")
    ap.add_argument("--factory-id", type=int)
    args = ap.parse_args(argv)
    files = sorted(p for p in args.target.iterdir() if p.suffix.lower() in (".pdf", ".csv")) if args.target.is_dir() else [args.target]
    if not files:
        # print("Aucun fichier .pdf/.csv trouvé.", file=sys.stderr)
        print("No .pdf or .csv file found.", file=sys.stderr)
        return 1
    for f in files:
        try:
            data = run(f, args.factory_id)
        except Exception as exc:  # fichier illisible : on le dit, on ne plante pas tout le lot
            data = {"file": f.name, "kind": "error", "status": "FAILED", "warnings": [f"{type(exc).__name__}: {exc}"]}
        text = json.dumps(data, ensure_ascii=False, indent=2)
        if args.out:
            args.out.mkdir(parents=True, exist_ok=True)
            (args.out / f"{f.stem}.json").write_text(text, encoding="utf-8")
            print(f"{f.name:45s} -> {data['kind']:16s} {data['status']}  ({args.out / (f.stem + '.json')})")
        else:
            print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
