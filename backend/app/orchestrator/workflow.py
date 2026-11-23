"""Entry point of the worker: runs the agent pipeline with its own database session."""
import asyncio

from loguru import logger

from app.core.database import SessionLocal
from app.services.agent_orchestrator import run_analysis_agents


def run_workflow(analysis_id: int, triggered_by: int) -> dict:
    """Run Agents 2 -> 3 -> 4 -> 5 for one analysis (called by the Celery task).

    The orchestrator saves every result and every status itself (COMPLETED or
    ERROR), so the API and the admin page only read the database.
    """
    db = SessionLocal()
    try:
        result = asyncio.run(run_analysis_agents(db, analysis_id, triggered_by))
        return {
            "status": result["status"],
            "analysis_id": analysis_id,
            "application_id": result["application_id"],
        }
    except Exception as exc:
        # The error is already saved on the analysis and the application (status ERROR)
        logger.error("Worker: analysis {} failed: {}", analysis_id, exc)
        return {"status": "error", "analysis_id": analysis_id, "error": str(exc)}
    finally:
        db.close()
