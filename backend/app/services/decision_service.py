"""The administrator's decision on an analysed request.

After the analysis (Agents 2 to 5), the request is ANALYSIS_COMPLETED. The admin
reads the score and the report, then decides:

| Decision              | Request status          | Public site |
|-----------------------|-------------------------|-------------|
| GRANTED               | CERTIFIED               | listed      |
| CONDITIONAL           | CONDITIONALLY_CERTIFIED | listed      |
| REJECTED              | REJECTED                | not listed  |
| CORRECTIONS_REQUESTED | NEEDS_REVISION          | not listed  |

The AI only recommends: the decision is always the admin's. One decision per
analysis (unique analysis_id in the decision table). Each decision writes a row
in application_status_history.
"""
from datetime import date

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.analysis import Analysis
from app.models.application import Application
from app.models.application_status_history import ApplicationStatusHistory
from app.models.decision import Decision
from app.models.enums import AnalysisStatus, ApplicationStatus, DecisionStatus

STATUS_AFTER = {
    DecisionStatus.GRANTED: ApplicationStatus.CERTIFIED,
    DecisionStatus.CONDITIONAL: ApplicationStatus.CONDITIONALLY_CERTIFIED,
    DecisionStatus.REJECTED: ApplicationStatus.REJECTED,
    DecisionStatus.CORRECTIONS_REQUESTED: ApplicationStatus.NEEDS_REVISION,
}
REASONS = {
    DecisionStatus.GRANTED: "Certified by the administrator",
    DecisionStatus.CONDITIONAL: "Certified with conditions by the administrator",
    DecisionStatus.REJECTED: "Rejected by the administrator",
    DecisionStatus.CORRECTIONS_REQUESTED: "Corrections requested by the administrator",
}
# Only a certification has a validity date
CERTIFYING = (DecisionStatus.GRANTED, DecisionStatus.CONDITIONAL)


def decide(
    db: Session,
    application_id: int,
    admin_id: int,
    decision: DecisionStatus,
    justification: str,
    valid_until: date | None = None,
) -> Decision:
    """Save the decision on the latest analysis and move the request to its new status."""
    application = (
        db.query(Application)
        .filter(Application.id == application_id, Application.status != ApplicationStatus.DRAFT)
        .with_for_update()
        .first()
    )
    if application is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Application not found")
    if application.status != ApplicationStatus.ANALYSIS_COMPLETED:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "A decision can only be taken on a request whose analysis is completed",
        )

    analysis = (
        db.query(Analysis)
        .filter(Analysis.application_id == application.id)
        .order_by(Analysis.attempt_number.desc())
        .first()
    )
    if analysis is None or analysis.status != AnalysisStatus.COMPLETED:
        raise HTTPException(status.HTTP_409_CONFLICT, "The latest analysis is not completed")

    if decision not in CERTIFYING:
        valid_until = None
    elif valid_until is not None and valid_until <= date.today():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "The validity date must be in the future")

    row = Decision(
        application_id=application.id,
        analysis_id=analysis.id,
        decided_by=admin_id,
        decision=decision,
        justification=justification.strip(),
        valid_until=valid_until,
    )
    new_status = STATUS_AFTER[decision]
    db.add(row)
    db.add(ApplicationStatusHistory(
        application_id=application.id,
        from_status=application.status,
        to_status=new_status,
        changed_by=admin_id,
        reason=REASONS[decision],
    ))
    application.status = new_status
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "This analysis already has a decision") from exc
    db.refresh(row)
    return row
