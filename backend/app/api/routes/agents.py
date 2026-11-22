"""HTTP routes to trigger AI agents."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.config import settings
from app.core.dependencies import require_admin
from app.models.enums import StandardStatus
from app.models.user import User
from app.services import standard_service
from app.services import agent_5_service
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
            detail="L’extraction est réservée aux versions en brouillon.",
        )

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



@router.post("/agent-5/test/{scenario_name}")
async def test_agent_5(
    scenario_name: str,
    db: Session = Depends(get_db),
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