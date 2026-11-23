"""Celery tasks. Only ids go through Redis, never ORM objects or files."""
from app.orchestrator.workflow import run_workflow
from app.workers.celery_app import celery_app


@celery_app.task(name="run_analysis")
def run_analysis(analysis_id: int, triggered_by: int) -> dict:
    """Run Agents 2 to 5 on an analysis already created by the API.

    No automatic retry: running the analysis again is an admin decision
    (button "Run the analysis again"), which creates a new attempt.
    """
    return run_workflow(analysis_id, triggered_by)
