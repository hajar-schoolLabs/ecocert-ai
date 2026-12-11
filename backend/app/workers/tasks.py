"""Celery tasks. Only ids go through Redis, never ORM objects or files."""
from loguru import logger

from app.core.database import SessionLocal
from app.orchestrator.workflow import run_workflow
from app.workers.celery_app import celery_app


@celery_app.task(name="run_analysis")
def run_analysis(analysis_id: int, triggered_by: int) -> dict:
    """Run Agents 2 to 5 on an analysis already created by the API.

    No automatic retry: running the analysis again is an admin decision
    (button "Run the analysis again"), which creates a new attempt.
    """
    return run_workflow(analysis_id, triggered_by)


@celery_app.task(name="run_extraction")
def run_extraction(standard_id: int, version_number: int) -> dict:
    """Agent 1 on a standard PDF (about 8 min with mistral on CPU).

    It ran inside the HTTP request: the admin page waited without any news, and a
    closed tab or a proxy timeout lost the answer. The admin page now reads the
    task state (GET /api/agents/extractions/{task_id}). Never raises: the error
    is returned so the page can show it.
    """
    from app.services import agent_1_service

    db = SessionLocal()
    try:
        agent_1_service.execute_agent_1_for_version(db, standard_id, version_number)
        return {"status": "success", "standard_id": standard_id, "version_number": version_number}
    except Exception as exc:
        logger.error("Worker: Agent 1 failed on standard {} v{}: {}", standard_id, version_number, exc)
        return {"status": "error", "error": str(exc)[:500]}
    finally:
        db.close()
