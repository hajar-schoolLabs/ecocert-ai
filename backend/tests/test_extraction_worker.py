"""Agent 1 in the Celery worker: queued by the route, followed by the admin page."""
from datetime import datetime, timezone
from types import SimpleNamespace

import celery.result
import pytest

from app.core.config import settings
from app.models.enums import StandardStatus
from app.models.standard import Standard
from app.models.standard_version import StandardVersion
from app.services import agent_1_service
from app.workers import tasks


class FakeSession:
    closed = False

    def close(self):
        self.closed = True


def test_the_task_runs_agent_1_with_its_own_session(monkeypatch):
    session, calls = FakeSession(), []
    monkeypatch.setattr(tasks, "SessionLocal", lambda: session)
    monkeypatch.setattr(agent_1_service, "execute_agent_1_for_version",
                        lambda db, standard_id, version: calls.append((db, standard_id, version)))

    assert tasks.run_extraction.run(3, 1) == {"status": "success", "standard_id": 3, "version_number": 1}
    assert calls == [(session, 3, 1)] and session.closed


def test_the_task_returns_the_error_instead_of_raising(monkeypatch):
    session = FakeSession()
    monkeypatch.setattr(tasks, "SessionLocal", lambda: session)

    def broken(db, standard_id, version):
        raise RuntimeError("Ollama unreachable")
    monkeypatch.setattr(agent_1_service, "execute_agent_1_for_version", broken)

    assert tasks.run_extraction.run(3, 1) == {"status": "error", "error": "Ollama unreachable"}
    assert session.closed


@pytest.fixture
def draft(db_session, admin) -> StandardVersion:
    standard = Standard(name="EHS Cement", sector="Cement", created_by=admin.id)
    db_session.add(standard)
    db_session.flush()
    row = StandardVersion(standard_id=standard.id, version_number=1, status=StandardStatus.DRAFT,
                          source_document_key="standards/x.pdf")
    db_session.add(row)
    db_session.commit()
    return row


def test_the_route_queues_the_extraction(client, login, admin, draft, monkeypatch):
    monkeypatch.setattr(settings, "AI_ENABLED", True)
    monkeypatch.setattr(settings, "USE_WORKER", True)
    queued = []
    monkeypatch.setattr(tasks.run_extraction, "delay",
                        lambda *args: queued.append(args) or SimpleNamespace(id="task-1"))

    response = client.post(
        f"/api/agents/standards/{draft.standard_id}/versions/1/extract-criteria",
        headers=login(admin.email))

    assert response.status_code == 200
    assert response.json()["status"] == "queued" and response.json()["task_id"] == "task-1"
    assert queued == [(draft.standard_id, 1)]


@pytest.mark.parametrize("state, result, expected", [
    ("PENDING", None, {"status": "waiting"}),
    ("STARTED", None, {"status": "running"}),
    ("SUCCESS", {"status": "success"}, {"status": "success"}),
    ("SUCCESS", {"status": "error", "error": "Ollama unreachable"},
     {"status": "error", "detail": "Ollama unreachable"}),
    ("FAILURE", RuntimeError("killed"), {"status": "error", "detail": "killed"}),
])
def test_the_page_reads_the_task_state(client, login, admin, monkeypatch, state, result, expected):
    monkeypatch.setattr(celery.result, "AsyncResult",
                        lambda task_id, app=None: SimpleNamespace(state=state, result=result))
    response = client.get("/api/agents/extractions/task-1", headers=login(admin.email))
    assert response.json() == {"task_id": "task-1", **expected}


def test_only_an_admin_reads_the_task_state(client, register_and_login):
    response = client.get("/api/agents/extractions/task-1", headers=register_and_login("f@example.com"))
    assert response.status_code == 403
