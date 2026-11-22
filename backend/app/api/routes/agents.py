"""HTTP routes to trigger AI agents."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.config import settings
from app.core.dependencies import require_admin
from app.models.enums import StandardStatus
from app.models.user import User
from app.services import standard_service

router = APIRouter()


@router.get("/status")
def agent_status():
    return {"status": "ready"}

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
    evaluation_date: str,
    sensor_date_column: str | None = None,
    sensor_columns: list[dict] | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    """Trigger Agent 3 (verification) for an analysis.
    `evaluation_date` must be an ISO date string.
    Optional sensor configuration can be supplied.
    """
    from app.services import agent_3_service, agent_2_service
    from datetime import datetime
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
            evaluation_date=datetime.fromisoformat(evaluation_date).date(),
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
