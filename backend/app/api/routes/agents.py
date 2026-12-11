"""HTTP routes to trigger AI agents."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.config import settings
from app.core.dependencies import require_admin
from app.models.enums import StandardStatus
from app.models.user import User
from app.services import standard_service
# from app.services import agent_5_service  # unused
from app.agents.mocks.agent_5_mocks import ALL_SCENARIOS
from app.agents.agent_5_report import run_agent_5
from app.services.agent_orchestrator import run_application_pipeline

router = APIRouter()


@router.get("/status")
def agent_status():
    from app.services.agent_orchestrator import _build_crewai_plan

    return {
        "status": "ready",
        "pipeline": _build_crewai_plan(),
    }


@router.post("/pipelines/applications/{application_id}/run")
async def run_application_agent_pipeline(
    application_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    """Run Agents 2-5 for one submitted application."""
    if not settings.AI_ENABLED:
        raise HTTPException(
            status_code=503,
            detail="AI features are disabled. Set AI_ENABLED=true and use the AI image.",
        )
    if settings.USE_WORKER:
        return _queue_application_pipeline(db, application_id, user.id)
    try:
        return await run_application_pipeline(
            db,
            application_id,
            triggered_by=user.id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


class BatchRunRequest(BaseModel):
    application_ids: list[int] = Field(min_length=1, max_length=50)


@router.post("/pipelines/applications/run-batch")
def run_application_pipelines(
    body: BatchRunRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    """Queue the analysis of several requests at once (spec §3.2: "one or several").

    Each request is checked on its own: a refused one (wrong status, no criteria)
    does not stop the others. The worker runs them one after another.
    """
    if not settings.AI_ENABLED:
        raise HTTPException(
            status_code=503,
            detail="AI features are disabled. Set AI_ENABLED=true and use the AI image.",
        )
    if not settings.USE_WORKER:
        raise HTTPException(
            status_code=409,
            detail="Launching several requests needs the Celery worker (docker-compose.ai.yml).",
        )
    results = []
    for application_id in dict.fromkeys(body.application_ids):  # same order, no duplicates
        try:
            results.append(_queue_application_pipeline(db, application_id, user.id))
        except HTTPException as exc:
            db.rollback()
            results.append({"status": "refused", "application_id": application_id,
                            "detail": exc.detail})
    return {
        "queued": sum(r["status"] == "queued" for r in results),
        "refused": sum(r["status"] == "refused" for r in results),
        "results": results,
    }


def _queue_application_pipeline(db: Session, application_id: int, user_id: int) -> dict:
    """Create the analysis now, and let the Celery worker run Agents 2-5.

    The answer comes back at once (status "queued"); the admin page then reads
    the application until it leaves PROCESSING.
    """
    from app.services.agent_orchestrator import start_application_analysis
    from app.workers.tasks import run_analysis

    try:
        analysis = start_application_analysis(db, application_id, triggered_by=user_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        run_analysis.delay(analysis.id, user_id)
    except Exception as exc:
        # Redis not reachable: the analysis must not stay PROCESSING forever
        _mark_queue_failure(db, analysis.id, user_id, exc)
        raise HTTPException(
            status_code=503,
            detail="The analysis queue (Redis) is not reachable. Try again later.",
        ) from exc
    return {
        "status": "queued",
        "application_id": application_id,
        "analysis_id": analysis.id,
        "attempt_number": analysis.attempt_number,
    }


def _mark_queue_failure(db: Session, analysis_id: int, user_id: int, exc: Exception) -> None:
    from datetime import datetime, timezone

    from app.models.analysis import Analysis
    from app.models.enums import AnalysisStatus, ApplicationStatus
    from app.services.agent_orchestrator import _change_status

    analysis = db.get(Analysis, analysis_id)
    analysis.status = AnalysisStatus.ERROR
    analysis.finished_at = datetime.now(timezone.utc)
    analysis.error_message = f"Could not queue the analysis: {exc}"[:1000]
    _change_status(db, analysis.application, ApplicationStatus.ERROR, user_id,
                   "The analysis could not be queued (Redis not reachable)")
    db.commit()


@router.post("/standards/{standard_id}/versions/{version_number}/extract-criteria")
def extract_criteria(
    standard_id: int,
    version_number: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    """
    Trigger Agent 1 to extract structured criteria from the standard PDF.
    Result is stored in StandardVersion.extracted_criteria.
    After this, the version can be published.
    """
    if not settings.AI_ENABLED:
        raise HTTPException(
            status_code=503,
            detail="AI features are disabled. Set AI_ENABLED=true and use the AI image.",
        )

    version = standard_service.get_standard_version(
        db, standard_id, version_number
    )
    if version.status != StandardStatus.DRAFT:
        raise HTTPException(
            status_code=409,
            # detail="L’extraction est réservée aux versions en brouillon.",
            detail="Extraction is only allowed on draft versions.",
        )

    if settings.USE_WORKER:
        # Agent 1 runs in the worker: the answer comes back at once with a task id
        from app.workers.tasks import run_extraction

        try:
            task = run_extraction.delay(standard_id, version_number)
        except Exception as exc:
            raise HTTPException(
                503, "The task queue (Redis) is not reachable. Try again later.",
            ) from exc
        return {
            "status": "queued",
            "task_id": task.id,
            "standard_id": standard_id,
            "version_number": version_number,
        }

    try:
        from app.services import agent_1_service

        result = agent_1_service.execute_agent_1_for_version(
            db, standard_id, version_number
        )
        return {
            "status": "success",
            "message": "Agent 1 completed. Criteria extracted and stored.",
            "standard_id": standard_id,
            "version_number": version_number,
            "extracted_criteria": result,
        }
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))
    except RuntimeError as e:
        raise HTTPException(503, f"AI service unavailable: {e}")
    except Exception as e:
        raise HTTPException(500, "Agent 1 failed") from e

    
@router.get("/extractions/{task_id}")
def extraction_status(task_id: str, user: User = Depends(require_admin)):
    """State of an Agent 1 extraction queued in the worker.

    waiting (in the queue, maybe behind an analysis) -> running -> success | error
    """
    from celery.result import AsyncResult

    from app.workers.celery_app import celery_app

    result = AsyncResult(task_id, app=celery_app)
    state = result.state
    if state == "SUCCESS":
        value = result.result if isinstance(result.result, dict) else {}
        if value.get("status") == "error":
            return {"task_id": task_id, "status": "error", "detail": value.get("error")}
        return {"task_id": task_id, "status": "success"}
    if state == "FAILURE":
        return {"task_id": task_id, "status": "error", "detail": str(result.result)[:500]}
    return {"task_id": task_id, "status": "running" if state == "STARTED" else "waiting"}

    
@router.post("/analyses/{analysis_id}/extract-emissions")
def extract_emissions(
    analysis_id: int,    
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    ):
    """
    Trigger Agent 2 to extract declared emissions from the uploaded emission document.
    Result is stored in AgentExecution(agent_code=EMISSION).
    """
    try:
        from app.services import agent_2_service

        report = agent_2_service.execute_agent_2_for_analysis(db, analysis_id)
        return {
            "status": "success",
            "message": "Agent 2 completed. Emissions extracted.",
            "analysis_id": analysis_id,
            "report": report.model_dump(mode="json"),
        }
    except ValueError as e:
        raise HTTPException(400, str(e))
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except RuntimeError as e:
        raise HTTPException(409, str(e))
    except Exception as e:
        raise HTTPException(500, f"Agent 2 failed: {e}") from e

# agent 3 route
@router.post("/analyses/{analysis_id}/verify")
def verify_analysis(
    analysis_id: int,
    evaluation_date: date,
    sensor_date_column: str | None = None,
    sensor_columns: list[dict] | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    """Trigger Agent 3 (verification) for an analysis.
    `evaluation_date` must be an ISO date (e.g. YYYY-MM-DD).
    Optional sensor configuration can be supplied.
    """
    # from app.services import agent_3_service, agent_2_service
    from app.services import agent_3_service  # agent_2_service was unused
    # from datetime import datetime
    from app.models import agent_execution, enums

    # Retrieve Agent 2 output (emissions) from DB
    emission_exec = (
        db.query(agent_execution.AgentExecution)
        .filter(
            agent_execution.AgentExecution.analysis_id == analysis_id,
            agent_execution.AgentExecution.agent_code == enums.AgentCode.EMISSION,
        )
        .first()
    )
    if emission_exec is None or emission_exec.status != enums.AgentStatus.COMPLETED:
        raise HTTPException(400, "Emission data not ready for verification")
    agent_2_output = emission_exec.output_json

    try:
        result = agent_3_service.execute_agent_3_for_analysis(
            db,
            analysis_id,
            agent_2_output,
            evaluation_date=evaluation_date,
            sensor_date_column=sensor_date_column,
            sensor_columns=sensor_columns or (),
        )
        return {
            "status": "success",
            "message": "Agent 3 completed. Verification stored.",
            "analysis_id": analysis_id,
            "verification": result.model_dump(mode="json"),
        }
    except Exception as e:
        raise HTTPException(500, f"Agent 3 failed: {e}") from e

#agent 4 route
@router.post("/analyses/{analysis_id}/score")
def score_analysis(
    analysis_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    """Run Agent 4 (scoring) for an analysis and store the result."""
    from app.services import agent_4_service
    try:
        result = agent_4_service.execute_agent_4(db, analysis_id)
        return {
            "status": "success",
            "message": "Agent 4 completed. Score stored.",
            "analysis_id": analysis_id,
            "scoring": result.model_dump(mode="json"),
        }
    except Exception as e:
        raise HTTPException(500, f"Agent 4 failed: {e}") from e



@router.post("/agent-5/test/{scenario_name}")
# async def test_agent_5(
#     scenario_name: str,
# ):
# The route had no sign-in check: anyone could make the server call Ollama.
async def test_agent_5(
    scenario_name: str,
    user: User = Depends(require_admin),
):
    """
    Test Agent 5 with mock data from one of the 5 scenarios.
    Useful for development before Agents 2-4 are ready.

    Scenarios: atlas_cement, beta_lime, gamma_power, delta_chemicals, epsilon_refinery
    """
    if scenario_name not in ALL_SCENARIOS:
        raise HTTPException(
            404,
            f"Scenario '{scenario_name}' not found. Available: {list(ALL_SCENARIOS.keys())}"
        )

    scenario = ALL_SCENARIOS[scenario_name]

    try:
        result = await run_agent_5(
            agent_1_output=scenario["agent_1"],
            agent_2_output=scenario["agent_2"],
            agent_3_output=scenario["agent_3"],
            agent_4_output=scenario["agent_4"],
        )
        return {
            "status": "success",
            "scenario": scenario_name,
            "report": result.to_db_format()
        }
    except ValueError as e:
        raise HTTPException(400, str(e))
    except RuntimeError as e:
        raise HTTPException(503, f"AI service unavailable: {e}")
    except Exception as e:
        raise HTTPException(500, f"Agent 5 failed: {e}")
