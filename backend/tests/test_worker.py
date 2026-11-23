"""Celery worker: the task passes only ids and calls the workflow."""
import pytest

from app.orchestrator import workflow
from app.workers import tasks
from app.workers.celery_app import celery_app


@pytest.fixture
def eager_celery():
    celery_app.conf.task_always_eager = True
    yield
    celery_app.conf.task_always_eager = False


def test_run_analysis_task_calls_the_workflow(monkeypatch, eager_celery):
    calls = []
    monkeypatch.setattr(
        tasks, "run_workflow",
        lambda analysis_id, triggered_by: calls.append((analysis_id, triggered_by)) or {"status": "success"},
    )

    result = tasks.run_analysis.delay(12, 7).get()

    assert calls == [(12, 7)]
    assert result == {"status": "success"}


def test_workflow_returns_error_instead_of_raising(monkeypatch):
    class FakeSession:
        closed = False

        def close(self):
            self.closed = True

    session = FakeSession()

    async def failing_agents(db, analysis_id, triggered_by):
        raise RuntimeError("Ollama unreachable")

    monkeypatch.setattr(workflow, "SessionLocal", lambda: session)
    monkeypatch.setattr(workflow, "run_analysis_agents", failing_agents)

    result = workflow.run_workflow(5, 7)

    assert result == {"status": "error", "analysis_id": 5, "error": "Ollama unreachable"}
    assert session.closed


def test_task_is_registered_with_json_only():
    assert "run_analysis" in celery_app.tasks
    assert celery_app.conf.accept_content == ["json"]
    assert celery_app.conf.worker_prefetch_multiplier == 1
