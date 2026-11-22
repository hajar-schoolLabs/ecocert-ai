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
from pathlib import Path

from app.agents.agent_2_emission import extract_emission_report
from app.agents.sensor_summary import is_sensor_log, summarize_sensor_logs


def run(path: Path, factory_id: int | None = None) -> dict:
    if path.suffix.lower() == ".csv":
        head = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()[:1]
        header = head[0].replace(";", ",").split(",") if head else []
        if is_sensor_log(header):
            result = summarize_sensor_logs(path)
            return {"file": path.name, "kind": "sensor_summary", **result.model_dump(mode="json")}
    report = extract_emission_report(path, factory_id=factory_id)
    data = {"file": path.name, "kind": "emission_report", **report.model_dump(mode="json")}
    if report.status == "FAILED":
        data["warnings"].append("No emission values found: this file is probably not an emission report "
                                "(permit and inspection reports are handled by the verification agent).")
    return data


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
