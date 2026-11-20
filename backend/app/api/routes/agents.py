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