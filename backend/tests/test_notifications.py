"""Notification emails: submission (factory + admins) and decision (factory).

send_email is replaced by a list, so no SMTP server is needed. TestClient runs
the BackgroundTasks before it returns the answer.
"""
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
from app.services import notification_service
from app.services.application_service import create_draft

PASSWORD = "Password123!"


@pytest.fixture
def sent(monkeypatch):
    outbox = []
    monkeypatch.setattr(
        notification_service, "send_email",
        lambda to, subject, body: outbox.append((to, subject, body)) or True,
    )
    return outbox


@pytest.fixture
def factory(db_session, admin) -> Factory:
    owner = User(name="Atlas", email="atlas@example.com",
                 password_hash=hash_password(PASSWORD), role=UserRole.FACTORY)
    db_session.add(owner)
    db_session.flush()
    row = Factory(user_id=owner.id, name="Atlas Cement", sector="Cement", country="Morocco")
    standard = Standard(name="EHS Cement", sector="Cement", created_by=admin.id)
    db_session.add_all([row, standard])
    db_session.flush()
    db_session.add(StandardVersion(standard_id=standard.id, version_number=1,
                                   status=StandardStatus.PUBLISHED, extracted_criteria={},
                                   validated_by=admin.id, published_at=datetime.now(timezone.utc)))
    db_session.commit()
    return row


def new_draft(db, factory) -> Application:
    version_id = db.query(StandardVersion.id).scalar()
    return create_draft(db, user_id=factory.user_id, standard_version_id=version_id)


def submit(client, login, application):
    return client.post(f"/api/applications/{application.id}/submit",
                       headers=login("atlas@example.com", PASSWORD))


def test_a_submission_emails_the_factory_and_every_active_admin(
    client, login, admin, db_session, factory, sent,
):
    other = User(name="Second admin", email="second@example.com",
                 password_hash="x", role=UserRole.ADMIN)
    inactive = User(name="Old admin", email="old@example.com",
                    password_hash="x", role=UserRole.ADMIN, is_active=False)
    db_session.add_all([other, inactive])
    db_session.commit()
    draft = new_draft(db_session, factory)

    assert submit(client, login, draft).status_code == 200

    recipients = [to for to, _, _ in sent]
    assert recipients == ["atlas@example.com", admin.email, "second@example.com"]
    to_factory, to_admin = sent[0], sent[1]
    assert f"request #{draft.id} received" in to_factory[1]
    assert "EHS Cement (version 1)" in to_factory[2]
    assert f"/factory/requests/{draft.id}" in to_factory[2]
    assert "Atlas Cement" in to_admin[1]
    assert "/admin/requests" in to_admin[2]
    assert "no analysis starts until you launch it" in to_admin[2]


def test_a_refused_submission_sends_nothing(client, login, admin, db_session, factory, sent):
    draft = new_draft(db_session, factory)
    assert submit(client, login, draft).status_code == 200
    sent.clear()

    # Already PENDING: the API answers 409 and no email goes out
    assert submit(client, login, draft).status_code == 409
    assert sent == []


def test_a_second_submission_after_corrections_says_so(
    client, login, admin, db_session, factory, sent,
):
    draft = new_draft(db_session, factory)
    submit(client, login, draft)
    row = db_session.get(Application, draft.id)
    db_session.add(ApplicationStatusHistory(
        application_id=row.id, from_status=row.status,
        to_status=ApplicationStatus.NEEDS_REVISION, changed_by=admin.id, reason="Fix the report",
    ))
    row.status = ApplicationStatus.NEEDS_REVISION
    db_session.commit()
    sent.clear()

    assert submit(client, login, draft).status_code == 200
    assert all("submitted again after corrections" in body for _, _, body in sent)


def test_a_broken_smtp_does_not_fail_the_submission(
    client, login, admin, db_session, factory, monkeypatch,
):
    monkeypatch.setattr(notification_service, "send_email", lambda *args: False)
    draft = new_draft(db_session, factory)
    response = submit(client, login, draft)
    assert response.status_code == 200
    assert response.json()["status"] == "PENDING"


@pytest.fixture
def analysed(db_session, admin, factory) -> Application:
    version_id = db_session.query(StandardVersion.id).scalar()
    row = Application(factory_id=factory.id, standard_version_id=version_id,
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


def decide(client, login, admin, application, decision, **extra):
    return client.post(
        f"/api/admin/applications/{application.id}/decision",
        json={"decision": decision,
              "justification": "All pollutants are below the limits.", **extra},
        headers=login(admin.email),
    )


def test_a_certification_emails_the_factory(client, login, admin, analysed, sent):
    valid_until = date.today() + timedelta(days=365)
    response = decide(client, login, admin, analysed, "GRANTED",
                      valid_until=valid_until.isoformat())
    assert response.status_code == 201

    assert len(sent) == 1
    to, subject, body = sent[0]
    assert to == "atlas@example.com"
    assert f"decision on request #{analysed.id}" in subject
    assert "has been certified." in body
    assert f"valid until {valid_until:%Y-%m-%d}" in body
    assert "public directory" in body
    assert "All pollutants are below the limits." in body


@pytest.mark.parametrize("decision, text", [
    ("REJECTED", "has been rejected."),
    ("CORRECTIONS_REQUESTED", "submit the request again"),
])
def test_other_decisions_email_the_factory(client, login, admin, analysed, sent, decision, text):
    assert decide(client, login, admin, analysed, decision).status_code == 201
    assert len(sent) == 1
    assert text in sent[0][2]
    assert "public directory" not in sent[0][2]


def test_a_refused_decision_sends_nothing(client, login, admin, analysed, sent):
    assert decide(client, login, admin, analysed, "GRANTED").status_code == 201
    sent.clear()
    assert decide(client, login, admin, analysed, "REJECTED").status_code == 409
    assert sent == []


def latest_analysis(db, application):
    db.expire_all()
    return db.query(Analysis).filter_by(application_id=application.id).one()


def test_a_completed_analysis_emails_every_admin(db_session, admin, analysed, sent):
    notification_service.notify_analysis_finished(db_session, latest_analysis(db_session, analysed).id)

    assert [to for to, _, _ in sent] == [admin.email]
    _, subject, body = sent[0]
    assert f"request #{analysed.id} completed (82.50/100)" in subject
    assert "AI recommendation: FAVORABLE" in body
    assert "/admin/requests" in body


def test_a_failed_analysis_emails_the_error(db_session, admin, analysed, sent):
    analysis = latest_analysis(db_session, analysed)
    analysis.status = AnalysisStatus.ERROR
    analysis.error_message = "Ollama unreachable"
    db_session.commit()

    notification_service.notify_analysis_finished(db_session, analysis.id)

    _, subject, body = sent[0]
    assert subject.endswith(f"request #{analysed.id} failed")
    assert "Error: Ollama unreachable" in body


def test_a_running_analysis_sends_nothing(db_session, analysed, sent):
    analysis = latest_analysis(db_session, analysed)
    analysis.status = AnalysisStatus.PROCESSING
    db_session.commit()
    notification_service.notify_analysis_finished(db_session, analysis.id)
    assert sent == []


def test_an_email_error_never_reaches_the_orchestrator(db_session, analysed, monkeypatch):
    def broken(*args):
        raise RuntimeError("template bug")
    monkeypatch.setattr(notification_service, "analysis_emails", broken)
    notification_service.notify_analysis_finished(db_session, latest_analysis(db_session, analysed).id)
