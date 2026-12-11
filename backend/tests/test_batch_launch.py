"""Launch the analysis of several requests at once (admin "Launch selected")."""
from datetime import datetime, timezone

import pytest

from app.core.config import settings
from app.models.analysis import Analysis
from app.models.application import Application
from app.models.enums import ApplicationStatus, StandardStatus, UserRole
from app.models.factory import Factory
from app.models.standard import Standard
from app.models.standard_version import StandardVersion
from app.models.user import User
from app.workers import tasks

URL = "/api/agents/pipelines/applications/run-batch"


@pytest.fixture
def queued(monkeypatch):
    monkeypatch.setattr(settings, "AI_ENABLED", True)
    monkeypatch.setattr(settings, "USE_WORKER", True)
    calls = []
    monkeypatch.setattr(tasks.run_analysis, "delay", lambda analysis_id, user_id: calls.append(analysis_id))
    return calls


@pytest.fixture
def requests_(db_session, admin):
    """Three factories: two PENDING requests and one already CERTIFIED."""
    standard = Standard(name="EHS Cement", sector="Cement", created_by=admin.id)
    db_session.add(standard)
    db_session.flush()
    version = StandardVersion(standard_id=standard.id, version_number=1,
                              status=StandardStatus.PUBLISHED,
                              extracted_criteria={"pollutants": {"NOx": 400.0}},
                              validated_by=admin.id, published_at=datetime.now(timezone.utc))
    db_session.add(version)
    db_session.flush()
    rows = []
    for index, status in enumerate([ApplicationStatus.PENDING, ApplicationStatus.PENDING,
                                    ApplicationStatus.CERTIFIED]):
        owner = User(name=f"F{index}", email=f"f{index}@example.com", password_hash="x",
                     role=UserRole.FACTORY)
        db_session.add(owner)
        db_session.flush()
        factory = Factory(user_id=owner.id, name=f"Factory {index}", sector="Cement", country="Morocco")
        db_session.add(factory)
        db_session.flush()
        row = Application(factory_id=factory.id, standard_version_id=version.id, status=status,
                          submitted_at=datetime.now(timezone.utc))
        db_session.add(row)
        rows.append(row)
    db_session.commit()
    return rows


def test_the_pending_requests_are_queued_and_the_others_refused(
    client, login, admin, db_session, requests_, queued,
):
    ids = [row.id for row in requests_]
    response = client.post(URL, json={"application_ids": ids + [ids[0]]}, headers=login(admin.email))

    assert response.status_code == 200
    data = response.json()
    assert (data["queued"], data["refused"]) == (2, 1)
    assert [r["application_id"] for r in data["results"]] == ids  # duplicate removed
    assert data["results"][2]["status"] == "refused"
    assert "cannot be analyzed" in data["results"][2]["detail"]
    assert len(queued) == 2

    db_session.expire_all()
    statuses = [db_session.get(Application, i).status for i in ids]
    assert statuses == [ApplicationStatus.PROCESSING, ApplicationStatus.PROCESSING,
                        ApplicationStatus.CERTIFIED]
    assert db_session.query(Analysis).count() == 2


def test_the_batch_needs_the_worker(client, login, admin, requests_, monkeypatch):
    monkeypatch.setattr(settings, "AI_ENABLED", True)
    monkeypatch.setattr(settings, "USE_WORKER", False)
    response = client.post(URL, json={"application_ids": [requests_[0].id]}, headers=login(admin.email))
    assert response.status_code == 409


def test_the_batch_is_for_admins_only(client, register_and_login, requests_, queued):
    response = client.post(URL, json={"application_ids": [requests_[0].id]},
                           headers=register_and_login("other@example.com"))
    assert response.status_code == 403


def test_an_empty_batch_is_refused(client, login, admin, queued):
    assert client.post(URL, json={"application_ids": []}, headers=login(admin.email)).status_code == 422
