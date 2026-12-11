"""Statistics of the admin dashboard (bonus of the spec: "statistical dashboard").

Mount in main.py:
    from app.api.routes import admin_stats
    app.include_router(admin_stats.router, prefix="/api/admin/stats", tags=["Admin: statistics"])

  GET /api/admin/stats   counters, requests per month, score ranges, pollutants
                         most often non-compliant, recent activity

Admin only. Drafts are never counted: they are private to the factory.
"""
from collections import Counter
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.dependencies import require_admin
from app.models.analysis import Analysis
from app.models.application import Application
from app.models.application_status_history import ApplicationStatusHistory
from app.models.criterion_result import CriterionResult
from app.models.decision import Decision
from app.models.enums import (
    AnalysisStatus, ApplicationStatus as AS, ComplianceStatus, DecisionStatus, StandardStatus,
)
from app.models.standard_version import StandardVersion

router = APIRouter(dependencies=[Depends(require_admin)])

MONTHS = 6
WAITING = (AS.PENDING, AS.ERROR)
IN_PROGRESS = (AS.PROCESSING,)
TO_DECIDE = (AS.ANALYSIS_COMPLETED,)
CERTIFIED = (AS.CERTIFIED, AS.CONDITIONALLY_CERTIFIED)


def _month_keys(today: datetime, count: int = MONTHS) -> list[str]:
    """The last `count` months, oldest first, as "2026-11"."""
    year, month = today.year, today.month
    keys = []
    for _ in range(count):
        keys.append(f"{year:04d}-{month:02d}")
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    return keys[::-1]


def _latest_completed(analyses: list[Analysis]) -> dict[int, Analysis]:
    """The last completed analysis of each request."""
    latest: dict[int, Analysis] = {}
    for analysis in analyses:
        current = latest.get(analysis.application_id)
        if current is None or analysis.attempt_number > current.attempt_number:
            latest[analysis.application_id] = analysis
    return latest


@router.get("")
def dashboard_stats(db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    applications = (
        db.query(Application)
        .options(joinedload(Application.factory))
        .filter(Application.status != AS.DRAFT)
        .all()
    )
    by_status = Counter(a.status.value for a in applications)

    completed = (
        db.query(Analysis)
        .join(Application)
        .filter(Analysis.status == AnalysisStatus.COMPLETED, Application.status != AS.DRAFT)
        .all()
    )
    latest = _latest_completed(completed)
    scores = [float(a.global_score) for a in latest.values() if a.global_score is not None]
    durations = [
        (a.finished_at - a.started_at).total_seconds() / 60
        for a in completed if a.finished_at and a.started_at
    ]
    failed_analyses = db.query(Analysis).filter(Analysis.status == AnalysisStatus.ERROR).count()

    decisions = db.query(Decision).all()
    final = [d for d in decisions if d.decision != DecisionStatus.CORRECTIONS_REQUESTED]
    granted = [d for d in final if d.decision in (DecisionStatus.GRANTED, DecisionStatus.CONDITIONAL)]

    # Requests per month (submission date), with the certified ones of the same month
    months = _month_keys(now)
    submitted = Counter(a.submitted_at.strftime("%Y-%m") for a in applications if a.submitted_at)
    certified_month = Counter(d.decided_at.strftime("%Y-%m") for d in granted if d.decided_at)

    # Pollutants most often non-compliant, on the latest completed analysis of each request
    failures = Counter()
    if latest:
        rows = (
            db.query(CriterionResult)
            .options(joinedload(CriterionResult.criterion))
            .filter(CriterionResult.analysis_id.in_([a.id for a in latest.values()]),
                    CriterionResult.compliance_status == ComplianceStatus.NON_COMPLIANT)
            .all()
        )
        failures = Counter(row.criterion.code for row in rows if row.criterion is not None)

    history = (
        db.query(ApplicationStatusHistory)
        .options(joinedload(ApplicationStatusHistory.application).joinedload(Application.factory))
        .filter(ApplicationStatusHistory.to_status != AS.DRAFT)
        .order_by(ApplicationStatusHistory.changed_at.desc(), ApplicationStatusHistory.id.desc())
        .limit(8)
        .all()
    )
    waiting = sorted((a for a in applications if a.status in WAITING),
                     key=lambda a: a.submitted_at or now)

    return {
        "generated_at": now,
        "counters": {
            "published_standards": db.query(StandardVersion)
            .filter(StandardVersion.status == StandardStatus.PUBLISHED).count(),
            "requests": len(applications),
            "waiting": sum(by_status.get(s.value, 0) for s in WAITING),
            "in_progress": sum(by_status.get(s.value, 0) for s in IN_PROGRESS),
            "to_decide": sum(by_status.get(s.value, 0) for s in TO_DECIDE),
            "certified": sum(by_status.get(s.value, 0) for s in CERTIFIED),
            "certified_factories": len({a.factory_id for a in applications if a.status in CERTIFIED}),
            "failed_analyses": failed_analyses,
        },
        "scores": {
            "average": round(sum(scores) / len(scores), 2) if scores else None,
            "best": max(scores) if scores else None,
            "ranges": {
                "certified": sum(s >= 80 for s in scores),
                "conditional": sum(60 <= s < 80 for s in scores),
                "rejected": sum(s < 60 for s in scores),
            },
        },
        "certification_rate": round(len(granted) / len(final) * 100, 1) if final else None,
        "average_analysis_minutes": round(sum(durations) / len(durations), 1) if durations else None,
        "by_status": dict(by_status),
        "per_month": [
            {"month": key, "submitted": submitted.get(key, 0), "certified": certified_month.get(key, 0)}
            for key in months
        ],
        "non_compliant_pollutants": [
            {"code": code, "count": count} for code, count in failures.most_common(6)
        ],
        "waiting_requests": [
            {"id": a.id, "factory": a.factory.name, "status": a.status.value, "submitted_at": a.submitted_at}
            for a in waiting[:5]
        ],
        "recent_activity": [
            {
                "application_id": h.application_id,
                "factory": h.application.factory.name if h.application and h.application.factory else None,
                "from_status": h.from_status.value if h.from_status and h.from_status != AS.DRAFT else None,
                "to_status": h.to_status.value,
                "changed_at": h.changed_at,
                "reason": h.reason,
            }
            for h in history
        ],
    }
