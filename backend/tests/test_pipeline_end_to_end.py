"""End-to-end test of the analysis pipeline (orchestrator), on the ecocert_test database.

Agents 2, 3 and 4 run for real on the Atlas Cement files in tests/fixtures.
Only Ollama is replaced:
- Agent 3: the fake gives the facts a model would read in the permit and the
  inspection report, with quotes copied from the PDF text (Agent 3 checks them);
- Agent 5: the fake answers like the model, with a whole-number score.
"""
import asyncio
import hashlib
import json
import re
import shutil
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from app.agents import agent_3_verif, agent_5_report
from app.agents.output_schemas.agent_3_schema import ExtractedDocumentFacts
from app.core.config import settings
from app.core.security import hash_password
from app.models.agent_execution import AgentExecution
from app.models.analysis import Analysis
from app.models.application import Application
from app.models.application_status_history import ApplicationStatusHistory
from app.models.document import Document
from app.models.enums import (
    AgentCode, AgentStatus, AnalysisStatus, ApplicationStatus, DocumentType,
    StandardStatus, UserRole,
)
from app.models.factory import Factory
from app.models.standard import Standard
from app.models.standard_version import StandardVersion
from app.models.user import User
from app.services import agent_orchestrator
from app.services.agent_orchestrator import run_application_pipeline

FIXTURES = Path(__file__).parent / "fixtures"

CRITERIA = {
    "standard_name": "EHS Guidelines Cement and Lime Manufacturing",
    "sector": "cement",
    "pollutants": {"NOx": 600.0, "SO2": 400.0, "PM": 30.0},
    "permit_required": True,
    "inspection_required": True,
    "additional_pollutants": {"HCl": None, "HF": None, "TOC": None},
    "additional_requirements": [],
}

FILES = {
    DocumentType.EMISSION: ("atlas_cement_emission_report.pdf", "application/pdf"),
    DocumentType.PERMIT: ("atlas_cement_permit.pdf", "application/pdf"),
    DocumentType.INSPECTION: ("atlas_cement_inspection_report.pdf", "application/pdf"),
    DocumentType.SENSORS: ("atlas_cement_sensor_logs.csv", "text/csv"),
}


def cite(page: int, quote: str) -> dict:
    return {"page": page, "quote": quote}


# What a model reads in the two PDFs. Each quote is copied from the PDF text.
FACTS = {
    "permit": {
        "factory_name": "Atlas Cement Co.",
        "factory_name_evidence": cite(1, "Raison sociale Atlas Cement Co."),
        "issue_date": "2022-01-01",
        "issue_date_evidence": cite(1, "Date de délivrance 01/01/2022"),
        "expiry_date": "2027-12-31",
        "expiry_date_evidence": cite(1, "Date d'expiration 31/12/2027"),
    },
    "inspection_report": {
        "factory_name": "Atlas Cement Co.",
        "factory_name_evidence": cite(1, "Usine inspectée Atlas Cement Co."),
        "inspection_date": "2024-06-15",
        "inspection_date_evidence": cite(1, "Date d'inspection 15/06/2024"),
        "conclusion": "CONFORME",
        "conclusion_evidence": cite(1, "Conclusion CONFORME"),
    },
}


def fake_agent_3_extraction(document_type, pages):
    return ExtractedDocumentFacts(**FACTS[document_type])


class FakeAgent5Client:
    """Answers like the model: copies the Agent 4 score (as a whole number) and decision."""

    def chat(self, model, messages, **kwargs):
        prompt = messages[0]["content"]
        score = float(re.search(r'"overall_score":\s*([\d.]+)', prompt).group(1))
        decision = re.search(r'"decision":\s*"(\w+)"', prompt).group(1)
        report = {
            "factory_summary": "Atlas Cement Co., cement plant, EHS Cement standard.",
            "analysis": ["NOx, SO2 and PM are below the limits."],
            "compliant_pollutants": ["NOx", "SO2", "PM"],
            "non_compliant_pollutants": [],
            "inconsistencies": [],
            "permit_status": "valid",
            "inspection_status": "compliant",
            "score": round(score),
            "recommendation": "FAVORABLE",
            "decision": decision,
            "conclusion": "The factory meets the standard.",
        }
        return {"message": {"content": json.dumps(report)}}


@pytest.fixture
def storage(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture
def fake_ollama(monkeypatch):
    monkeypatch.setattr(agent_3_verif, "run_agent_3_document_extraction", fake_agent_3_extraction)
    monkeypatch.setattr(agent_5_report, "_get_ollama_client", lambda: FakeAgent5Client())


@pytest.fixture
def application(db_session, admin, storage) -> Application:
    """A submitted Atlas Cement request (PENDING) with its four documents."""
    owner = User(name="Atlas", email="atlas@example.com",
                 password_hash=hash_password("Password123!"), role=UserRole.FACTORY)
    db_session.add(owner)
    db_session.flush()
    factory = Factory(user_id=owner.id, name="Atlas Cement Co.", sector="Cement", country="France")
    standard = Standard(name="EHS Cement", sector="Cement", created_by=admin.id)
    db_session.add_all([factory, standard])
    db_session.flush()
    version = StandardVersion(standard_id=standard.id, version_number=1,
                              status=StandardStatus.PUBLISHED, extracted_criteria=CRITERIA,
                              validated_by=admin.id, published_at=datetime.now(timezone.utc))
    db_session.add(version)
    db_session.flush()
    row = Application(factory_id=factory.id, standard_version_id=version.id,
                      status=ApplicationStatus.PENDING, submitted_at=datetime.now(timezone.utc))
    db_session.add(row)
    db_session.flush()

    for document_type, (name, mime) in FILES.items():
        key = f"applications/{row.id}/{name}"
        target = storage / key
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(FIXTURES / name, target)
        content = target.read_bytes()
        db_session.add(Document(
            application_id=row.id, document_type=document_type, original_filename=name,
            storage_key=key, mime_type=mime, size_bytes=len(content),
            sha256=hashlib.sha256(content).hexdigest(),
        ))
    db_session.commit()
    return row


def run(db, application, admin):
    return asyncio.run(run_application_pipeline(
        db, application.id, triggered_by=admin.id, evaluation_date=date(2025, 6, 1),
    ))


def test_pipeline_runs_agents_2_to_5_and_completes_the_request(
    db_session, admin, application, fake_ollama,
):
    result = run(db_session, application, admin)

    assert result["status"] == "success"
    db_session.expire_all()
    analysis = db_session.get(Analysis, result["analysis_id"])
    assert analysis.status == AnalysisStatus.COMPLETED
    assert analysis.application.status == ApplicationStatus.ANALYSIS_COMPLETED
    assert analysis.global_score is not None
    assert analysis.report

    rows = {row.agent_code: row for row in
            db_session.query(AgentExecution).filter_by(analysis_id=analysis.id)}
    assert set(rows) == {AgentCode.EMISSION, AgentCode.VERIFICATION,
                         AgentCode.SCORING, AgentCode.REPORT}
    assert all(row.status == AgentStatus.COMPLETED for row in rows.values())


@pytest.fixture
def notified(monkeypatch):
    calls = []
    monkeypatch.setattr(agent_orchestrator.notification_service, "notify_analysis_finished",
                        lambda db, analysis_id: calls.append(db.get(Analysis, analysis_id).status))
    return calls


def test_the_admins_are_emailed_when_the_analysis_completes(
    db_session, admin, application, fake_ollama, notified,
):
    run(db_session, application, admin)
    assert notified == [AnalysisStatus.COMPLETED]


def test_the_admins_are_emailed_when_the_analysis_fails(
    db_session, admin, application, fake_ollama, notified, monkeypatch,
):
    def scoring_fails(db, analysis_id):
        raise ValueError("Agent 4 failed")
    monkeypatch.setattr(agent_orchestrator, "execute_agent_4", scoring_fails)
    with pytest.raises(ValueError):
        run(db_session, application, admin)
    assert notified == [AnalysisStatus.ERROR]


def test_pipeline_compares_the_sensor_logs(db_session, admin, application, fake_ollama):
    """The orchestrator must tell Agent 3 which CSV columns hold the date and the pollutants."""
    result = run(db_session, application, admin)

    sensors = next(d for d in result["agent_3_output"]["documents"] if d["type"] == "sensors")
    assert "Sensor pollutant and unit metadata is missing." not in sensors["review_reasons"]
    assert {c["pollutant"] for c in sensors["sensor_coverage"]} == {"NOx", "SO2", "PM"}


def test_pipeline_records_the_status_changes(db_session, admin, application, fake_ollama):
    run(db_session, application, admin)

    changes = [(h.from_status, h.to_status) for h in
               db_session.query(ApplicationStatusHistory)
               .filter_by(application_id=application.id).order_by(ApplicationStatusHistory.id)]
    assert changes == [
        (ApplicationStatus.PENDING, ApplicationStatus.PROCESSING),
        (ApplicationStatus.PROCESSING, ApplicationStatus.ANALYSIS_COMPLETED),
    ]


@pytest.mark.parametrize("score", [75.0, 82.67])
def test_agent_5_accepts_the_agent_4_score_with_decimals(monkeypatch, score):
    """Agent 4 rounds to 2 decimals; the report keeps the whole number."""
    monkeypatch.setattr(agent_5_report, "_get_ollama_client", lambda: FakeAgent5Client())
    agent_4 = {"overall_score": score, "decision": "Conditional", "recommendation": "CONDITIONAL"}

    report = asyncio.run(agent_5_report.run_agent_5(CRITERIA, {"status": "OK"},
                                                    {"documents": []}, agent_4))

    assert report.score == round(score)


def test_a_failing_agent_sets_the_request_to_error(db_session, admin, application, monkeypatch):
    def broken(document_type, pages):
        raise RuntimeError("Ollama unreachable")
    monkeypatch.setattr(agent_3_verif, "run_agent_3_document_extraction", broken)
    monkeypatch.setattr(agent_5_report, "_get_ollama_client", lambda: FakeAgent5Client())
    # Agent 3 keeps going when the model fails (the documents need review);
    # make Agent 4 fail instead, to check the error path of the orchestrator.
    # application.standard_version.extracted_criteria = None
    # db_session.commit()
    # Missing criteria are now refused before the analysis starts (see the test below),
    # so Agent 4 is made to fail directly.
    def scoring_fails(db, analysis_id):
        raise ValueError("Agent 4 failed")
    monkeypatch.setattr(agent_orchestrator, "execute_agent_4", scoring_fails)

    with pytest.raises(Exception):
        run(db_session, application, admin)

    db_session.expire_all()
    analysis = db_session.query(Analysis).filter_by(application_id=application.id).one()
    assert analysis.status == AnalysisStatus.ERROR
    assert analysis.error_message
    assert analysis.application.status == ApplicationStatus.ERROR
    changes = [h.to_status for h in db_session.query(ApplicationStatusHistory)
               .filter_by(application_id=application.id).order_by(ApplicationStatusHistory.id)]
    assert changes == [ApplicationStatus.PROCESSING, ApplicationStatus.ERROR]


def test_a_standard_without_criteria_is_refused_before_any_agent_runs(
    client, db_session, admin, login, application, monkeypatch,
):
    monkeypatch.setattr(settings, "AI_ENABLED", True)
    monkeypatch.setattr(settings, "USE_WORKER", False)
    application.standard_version.extracted_criteria = None
    db_session.commit()

    response = client.post(f"/api/agents/pipelines/applications/{application.id}/run",
                           headers=login(admin.email))

    assert response.status_code == 400
    assert "no criteria extracted by Agent 1" in response.json()["detail"]
    db_session.expire_all()
    assert db_session.query(Analysis).filter_by(application_id=application.id).count() == 0
    assert db_session.get(type(application), application.id).status == ApplicationStatus.PENDING


def test_only_an_admin_can_start_the_pipeline(client, register_and_login, application):
    url = f"/api/agents/pipelines/applications/{application.id}/run"

    assert client.post(url).status_code == 401
    assert client.post(url, headers=register_and_login("other@example.com")).status_code == 403


def test_the_route_refuses_when_ai_is_disabled(client, admin, login, application, monkeypatch):
    monkeypatch.setattr(settings, "AI_ENABLED", False)

    response = client.post(f"/api/agents/pipelines/applications/{application.id}/run",
                           headers=login(admin.email))

    assert response.status_code == 503


def test_the_admin_detail_shows_the_latest_analysis(
    client, admin, login, db_session, application, fake_ollama,
):
    url = f"/api/admin/applications/{application.id}"
    assert client.get(url, headers=login(admin.email)).json()["latest_analysis"] is None

    run(db_session, application, admin)
    latest = client.get(url, headers=login(admin.email)).json()["latest_analysis"]

    assert latest["status"] == "COMPLETED"
    assert latest["global_score"] is not None
    assert latest["recommendation"] in {"FAVORABLE", "CONDITIONAL", "UNFAVORABLE"}
    assert [a["code"] for a in latest["agents"]] == ["EMISSION", "VERIFICATION", "SCORING", "REPORT"]
    # assert latest["report"]["recommendation"] == "FAVORABLE"
    # Agent 5 now copies the recommendation of Agent 4 (not the fake LLM answer)
    assert latest["report"]["recommendation"] == latest["recommendation"]
    assert latest["report"]["score"] == round(latest["global_score"])
    # Explainability: the same pollutants in the report and in the Agent 4 view
    codes = [row["code"] for row in latest["scoring"]["pollutant_details"]]
    assert {"NOx", "SO2", "PM"} <= set(codes)
    assert [row["code"] for row in latest["report"]["pollutant_details"]] == codes
    assert round(sum(latest["scoring"]["score_breakdown"].values()), 2) == latest["global_score"]


def test_a_pdf_as_sensor_logs_gives_a_clear_error(db_session, admin, application, storage, fake_ollama):
    """An old request with a PDF in the sensor slot stops with a sentence the admin understands."""
    sensors = next(d for d in application.documents if d.document_type == DocumentType.SENSORS)
    pdf_key = f"applications/{application.id}/sensors.pdf"
    shutil.copyfile(FIXTURES / "atlas_cement_permit.pdf", storage / pdf_key)
    sensors.storage_key, sensors.mime_type, sensors.original_filename = pdf_key, "application/pdf", "report.pdf"
    db_session.commit()

    with pytest.raises(ValueError, match="not a CSV file"):
        run(db_session, application, admin)

    db_session.expire_all()
    analysis = db_session.query(Analysis).filter_by(application_id=application.id).one()
    assert "report.pdf" in analysis.error_message and "codec" not in analysis.error_message


def test_the_admin_downloads_the_report_as_pdf(
    client, admin, login, register_and_login, db_session, application, fake_ollama,
):
    run(db_session, application, admin)
    url = f"/api/admin/applications/{application.id}/report.pdf"

    response = client.get(url, headers=login(admin.email))
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")
    assert client.get(url, headers=register_and_login("other@example.com")).status_code == 403


def test_the_factory_result_has_the_score_breakdown(
    client, admin, login, db_session, application, fake_ollama,
):
    run(db_session, application, admin)
    result = client.get(f"/api/applications/{application.id}/result",
                        headers=login("atlas@example.com", "Password123!")).json()

    assert set(result["score_breakdown"]) == {"pollutants", "coherence", "permit",
                                              "additional", "inspection", "history"}
    assert round(sum(result["score_breakdown"].values()), 2) == float(result["global_score"])


def test_the_factory_result_shows_its_declared_values(
    client, admin, login, db_session, application, fake_ollama,
):
    run(db_session, application, admin)
    result = client.get(f"/api/applications/{application.id}/result",
                        headers=login("atlas@example.com", "Password123!")).json()
    values = {row["code"]: row["retained_value"] for row in result["criteria"]}
    assert all(value is not None for code, value in values.items() if code in {"NOx", "SO2", "PM"})
    assert all("sensor_value" not in row for row in result["criteria"])
