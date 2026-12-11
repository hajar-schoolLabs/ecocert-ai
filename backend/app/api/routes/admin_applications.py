"""Demandes de certification vues par l'ADMINISTRATEUR (toutes les usines).

Montage dans main.py :
    from app.api.routes import admin_applications
    app.include_router(admin_applications.router, prefix="/api/admin/applications", tags=["Admin: applications"])

  GET /api/admin/applications?status=&q=   demandes envoyées (les brouillons ne sont jamais visibles), plus récentes d'abord
  GET /api/admin/applications/{id}         détail : usine, standard, documents actifs, historique des statuts
  POST /api/admin/applications/{id}/decision   decision of the admin after the analysis (decision_service)

Lecture seule (sauf la décision). Réservé au rôle ADMIN (require_admin). Pas de téléchargement de fichier ici.
"""
import json
from datetime import date
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload, selectinload

from app.agents.agent_5_report import _pollutant_details
from app.core.database import get_db
from app.core.dependencies import require_admin
from app.core.storage import StoragePathError, resolve_storage_path
from app.models.analysis import Analysis
from app.models.application import Application
from app.models.document import Document
from app.models.enums import AgentCode, DecisionStatus
from app.models.user import User
from app.services import decision_service, notification_service
from app.models.enums import ApplicationStatus as AS
from app.models.standard_version import StandardVersion
from app.services.pdf_report_service import generate_certification_report_pdf

router = APIRouter(dependencies=[Depends(require_admin)])


def _row(a: Application) -> dict:
    active_docs = [d for d in a.documents if d.superseded_at is None]
    return {
        "id": a.id,
        "status": a.status,
        "submitted_at": a.submitted_at,
        "updated_at": a.updated_at,
        "factory": {"id": a.factory.id, "name": a.factory.name, "sector": a.factory.sector, "country": a.factory.country},
        "standard_name": a.standard_version.standard.name,
        "version_number": a.standard_version.version_number,
        "documents_count": len(active_docs),
    }


def _load():
    return (
        joinedload(Application.factory),
        joinedload(Application.standard_version).joinedload(StandardVersion.standard),
        selectinload(Application.documents),
    )


@router.get("")
def list_applications(
    status: Annotated[AS | None, Query()] = None,
    q: Annotated[str, Query(max_length=100)] = "",
    db: Session = Depends(get_db),
):
    query = db.query(Application).options(*_load()).filter(Application.status != AS.DRAFT)  # un brouillon est privé
    if status:
        query = query.filter(Application.status == status)
    rows = [_row(a) for a in query.order_by(Application.submitted_at.desc(), Application.id.desc()).all()]
    q = q.strip().lower()
    return [r for r in rows if not q or q in r["factory"]["name"].lower()]


@router.get("/{application_id}")
def get_application(application_id: int, db: Session = Depends(get_db)):
    a = (
        db.query(Application)
        # .options(*_load(), selectinload(Application.status_history))
        .options(*_load(), selectinload(Application.status_history),
                 selectinload(Application.analyses).selectinload(Analysis.agent_executions),
                 selectinload(Application.analyses).selectinload(Analysis.decision))
        .filter(Application.id == application_id, Application.status != AS.DRAFT)
        .first()
    )
    if a is None:
        raise HTTPException(404, "Application not found")
    return {
        **_row(a),
        "documents": [
            {"id": d.id, "document_type": d.document_type, "original_filename": d.original_filename,
             "mime_type": d.mime_type, "size_bytes": d.size_bytes, "uploaded_at": d.uploaded_at}
            for d in sorted(a.documents, key=lambda d: d.id) if d.superseded_at is None
        ],
        # "status_history": [
        #     {"from_status": h.from_status, "to_status": h.to_status, "changed_at": h.changed_at, "reason": h.reason}
        #     for h in a.status_history
        # ],
        # The admin never sees the draft: rows written before this rule (None -> DRAFT,
        # DRAFT -> PENDING) are hidden or shown as the first submission.
        "status_history": [
            {"from_status": None if h.from_status == AS.DRAFT else h.from_status,
             "to_status": h.to_status, "changed_at": h.changed_at, "reason": h.reason}
            for h in a.status_history if h.to_status != AS.DRAFT
        ],
        # The last analysis (pipeline of Agents 2 to 5), shown under "Analysis" in the admin page
        "latest_analysis": _latest_analysis(a),
    }


AGENT_ORDER = [AgentCode.EMISSION, AgentCode.VERIFICATION, AgentCode.SCORING, AgentCode.REPORT]


def _latest_analysis(a: Application) -> dict | None:
    """Status, score and report of the last analysis, or None if no analysis ran yet."""
    if not a.analyses:
        return None
    analysis = max(a.analyses, key=lambda x: x.attempt_number)
    executions = {e.agent_code: e for e in analysis.agent_executions}
    try:
        report = json.loads(analysis.report) if analysis.report else None
    except ValueError:
        report = None
    return {
        "id": analysis.id,
        "attempt_number": analysis.attempt_number,
        "status": analysis.status,
        "started_at": analysis.started_at,
        "finished_at": analysis.finished_at,
        "global_score": float(analysis.global_score) if analysis.global_score is not None else None,
        "recommendation": analysis.recommendation,
        "error_message": analysis.error_message,
        "agents": [
            {"code": code, "status": executions[code].status, "error_message": executions[code].error_message}
            for code in AGENT_ORDER if code in executions
        ],
        "report": report,
        # Explainability from Agent 4: also shown for reports written before Agent 5 had it
        "scoring": _scoring(executions.get(AgentCode.SCORING)),
        # The admin decision taken on this analysis, if any
        "decision": _decision(analysis),
    }


def _scoring(execution) -> dict | None:
    """Score breakdown and per-pollutant explanation of a completed Agent 4."""
    output = execution.output_json if execution is not None else None
    if not isinstance(output, dict):
        return None
    return {
        "score_breakdown": output.get("score_breakdown") or {},
        "pollutant_details": _pollutant_details(output),
    }


def _decision(analysis: Analysis) -> dict | None:
    row = analysis.decision
    if row is None:
        return None
    return {"decision": row.decision, "justification": row.justification,
            "decided_at": row.decided_at, "valid_until": row.valid_until}


class DecisionIn(BaseModel):
    decision: DecisionStatus
    justification: str = Field(min_length=10, max_length=2000)
    valid_until: date | None = None


@router.post("/{application_id}/decision", status_code=201)
def take_decision(
    application_id: int,
    body: DecisionIn,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """The admin certifies, certifies with conditions, rejects, or asks for corrections."""
    row = decision_service.decide(db, application_id, admin.id, body.decision,
                                  body.justification, body.valid_until)
    # Spec §15: the factory is told about the decision by email, after the answer
    notification_service.queue_decision_emails(db, row, background_tasks)
    return {"decision": row.decision, "justification": row.justification,
            "decided_at": row.decided_at, "valid_until": row.valid_until}


@router.get("/{application_id}/documents/{document_id}/file")
def get_document_file(
    application_id: int,
    document_id: int,
    db: Session = Depends(get_db),
):
    """View or download an uploaded document (PDF or CSV) attached to an application."""
    doc = (
        db.query(Document)
        .filter(Document.id == document_id, Document.application_id == application_id)
        .first()
    )
    if not doc:
        raise HTTPException(404, "Document not found")
    try:
        file_path = resolve_storage_path(doc.storage_key)
    except StoragePathError as err:
        raise HTTPException(404, f"Invalid storage path: {err}")
    if not file_path.is_file():
        raise HTTPException(404, "Document file not found on disk")

    media_type = doc.mime_type or (
        "application/pdf" if doc.original_filename.lower().endswith(".pdf") else "text/csv"
    )
    return FileResponse(
        file_path,
        media_type=media_type,
        headers={"Content-Disposition": f'inline; filename="{doc.original_filename}"'},
    )


@router.get("/{application_id}/report/pdf")
@router.get("/{application_id}/report.pdf")
def get_report_pdf(
    application_id: int,
    db: Session = Depends(get_db),
):
    """Download the final certification report (Agent 5) as a PDF."""
    a = (
        db.query(Application)
        .options(
            *_load(),
            selectinload(Application.analyses).selectinload(Analysis.decision),
            selectinload(Application.analyses).selectinload(Analysis.agent_executions),
        )
        .filter(Application.id == application_id, Application.status != AS.DRAFT)
        .first()
    )
    if not a:
        raise HTTPException(404, "Application not found")
    if not a.analyses:
        raise HTTPException(404, "No analysis found for this application")

    latest = max(a.analyses, key=lambda x: x.attempt_number)
    if not latest.report:
        raise HTTPException(404, "No report available for this analysis")

    try:
        report_data = json.loads(latest.report)
    except Exception as exc:
        raise HTTPException(500, f"Malformed analysis report: {exc}")

    executions = {e.agent_code: e for e in latest.agent_executions}
    scoring = _scoring(executions.get(AgentCode.SCORING))
    if scoring:
        if not report_data.get("pollutant_details"):
            report_data["pollutant_details"] = scoring["pollutant_details"]
        if not report_data.get("score_breakdown"):
            report_data["score_breakdown"] = scoring["score_breakdown"]

    pdf_bytes = generate_certification_report_pdf(a, latest, report_data)
    filename = f"certification_report_request_{application_id}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

