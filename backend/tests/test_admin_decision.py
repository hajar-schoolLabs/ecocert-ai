"""The admin decision after the analysis, and its effect on the request and the public site."""
from datetime import date, datetime, timedelta, timezone

import pytest

from app.core.security import hash_password
from app.models.analysis import Analysis
from app.models.application import Application
from app.models.application_status_history import ApplicationStatusHistory
from app.models.enums import (
    AnalysisStatus, ApplicationStatus, Recommendation, StandardStatus, UserRole,
)
from app.models.factory import Factory
from app.models.standard import Standard
from app.models.standard_version import StandardVersion
from app.models.user import User

JUSTIFICATION = "All pollutants are below the limits of the standard."


@pytest.fixture
def analysed(db_session, admin) -> Application:
    """A request whose analysis is completed (score 82.5), waiting for the admin."""
    owner = User(name="Atlas", email="atlas@example.com",
                 password_hash=hash_password("Password123!"), role=UserRole.FACTORY)
    db_session.add(owner)
    db_session.flush()
    factory = Factory(user_id=owner.id, name="Atlas Cement", sector="Cement", country="Morocco")
    standard = Standard(name="EHS Cement", sector="Cement", created_by=admin.id)
    db_session.add_all([factory, standard])
    db_session.flush()
    version = StandardVersion(standard_id=standard.id, version_number=1,
                              status=StandardStatus.PUBLISHED, extracted_criteria={},
                              validated_by=admin.id, published_at=datetime.now(timezone.utc))
    db_session.add(version)
    db_session.flush()
    row = Application(factory_id=factory.id, standard_version_id=version.id,
                      status=ApplicationStatus.ANALYSIS_COMPLETED,
                      submitted_at=datetime.now(timezone.utc))
    db_session.add(row)
    db_session.flush()
    db_session.add(Analysis(application_id=row.id, attempt_number=1, triggered_by=admin.id,
                            status=AnalysisStatus.COMPLETED, global_score=82.5,
                            recommendation=Recommendation.FAVORABLE,
                            started_at=datetime.now(timezone.utc),
                            finished_at=datetime.now(timezone.utc)))
    db_session.commit()
    return row


def decide(client, headers, application, decision, justification=JUSTIFICATION, **extra):
    return client.post(f"/api/admin/applications/{application.id}/decision",
                       json={"decision": decision, "justification": justification, **extra},
                       headers=headers)


def status_of(db, application):
    db.expire_all()
    return db.get(Application, application.id).status


@pytest.mark.parametrize("decision, new_status, listed", [
    ("GRANTED", ApplicationStatus.CERTIFIED, True),
    ("CONDITIONAL", ApplicationStatus.CONDITIONALLY_CERTIFIED, True),
    ("REJECTED", ApplicationStatus.REJECTED, False),
    ("CORRECTIONS_REQUESTED", ApplicationStatus.NEEDS_REVISION, False),
])
def test_the_decision_sets_the_status_and_the_public_listing(
    client, login, admin, db_session, analysed, decision, new_status, listed,
):
    assert client.get("/api/public/factories").json() == []

    response = decide(client, login(admin.email), analysed, decision)

    assert response.status_code == 201, response.text
    assert status_of(db_session, analysed) == new_status
    names = [f["factory_name"] for f in client.get("/api/public/factories").json()]
    assert names == (["Atlas Cement"] if listed else [])
    last = (db_session.query(ApplicationStatusHistory).filter_by(application_id=analysed.id)
            .order_by(ApplicationStatusHistory.id.desc()).first())
    assert (last.from_status, last.to_status) == (ApplicationStatus.ANALYSIS_COMPLETED, new_status)


def test_the_admin_detail_and_the_factory_see_the_decision(
    client, login, admin, db_session, analysed,
):
    headers = login(admin.email)
    decide(client, headers, analysed, "CONDITIONAL", valid_until=str(date.today() + timedelta(days=365)))

    latest = client.get(f"/api/admin/applications/{analysed.id}", headers=headers).json()["latest_analysis"]
    assert latest["decision"]["decision"] == "CONDITIONAL"
    assert latest["decision"]["justification"] == JUSTIFICATION

    factory = login("atlas@example.com")
    result = client.get(f"/api/applications/{analysed.id}/result", headers=factory)
    assert result.status_code == 200, result.text
    assert result.json()["decision"]["decision"] == "CONDITIONAL"


def test_one_decision_per_analysis(client, login, admin, analysed):
    headers = login(admin.email)
    assert decide(client, headers, analysed, "GRANTED").status_code == 201
    assert decide(client, headers, analysed, "REJECTED").status_code == 409


def test_no_decision_before_the_analysis_is_completed(client, login, admin, db_session, analysed):
    analysed.status = ApplicationStatus.PENDING
    db_session.commit()

    assert decide(client, login(admin.email), analysed, "GRANTED").status_code == 409


def test_invalid_decisions_are_refused(client, login, admin, analysed):
    headers = login(admin.email)
    assert decide(client, headers, analysed, "GRANTED", justification="short").status_code == 422
    assert decide(client, headers, analysed, "MAYBE").status_code == 422
    past = str(date.today() - timedelta(days=1))
    assert decide(client, headers, analysed, "GRANTED", valid_until=past).status_code == 422


def test_only_an_admin_decides(client, login, analysed):
    assert decide(client, {}, analysed, "GRANTED").status_code == 401
    assert decide(client, login("atlas@example.com"), analysed, "GRANTED").status_code == 403
