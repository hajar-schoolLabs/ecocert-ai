"""Routes PUBLIQUES (sans connexion) pour le site public.

Montage dans main.py :
    from app.api.routes import auth, standards, applications, agents, public
    app.include_router(public.router, prefix="/api/public", tags=["Public"])

  GET /api/public/standards                         normes ayant au moins une version PUBLISHED
  GET /api/public/factories?q=&sector=&country=     usines certifiées (décision GRANTED ou CONDITIONAL, non expirée)
  GET /api/public/factories/{id}                    détail d'une usine certifiée
  GET /api/public/rankings                          classement des usines certifiées par score, par norme

Aucune donnée sensible : pas d'e-mail, de téléphone, de documents ni de rapport.
Les noms de champs sont ceux que lisent les gabarits du site public.
"""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.database import get_db
from app.models.application import Application
from app.models.decision import Decision
from app.models.enums import DecisionStatus, StandardStatus
from app.models.standard_version import StandardVersion

router = APIRouter()

CERTIFIED = (DecisionStatus.GRANTED, DecisionStatus.CONDITIONAL)


def standard_row(version: StandardVersion) -> dict:
    return {
        "id": version.standard.id,
        "label_name": version.standard.name,
        "sector": version.standard.sector,
        "description": version.standard.description,
        "version_number": version.version_number,
        "thresholds": {c.code: float(c.threshold_value) for c in sorted(version.criteria, key=lambda c: c.id)},
        "required_documents": [
            d.document_type.value for d in sorted(version.required_documents, key=lambda d: d.id) if d.is_required
        ],
    }


@router.get("/standards")
def public_standards(db: Session = Depends(get_db)):
    versions = (
        db.query(StandardVersion)
        .options(joinedload(StandardVersion.standard), selectinload(StandardVersion.criteria),
                 selectinload(StandardVersion.required_documents))
        .filter(StandardVersion.status == StandardStatus.PUBLISHED)
        .order_by(StandardVersion.standard_id, StandardVersion.version_number.desc())
        .all()
    )
    latest: dict[int, StandardVersion] = {}
    for v in versions:  # une ligne par norme : sa version publiée la plus récente
        latest.setdefault(v.standard_id, v)
    return sorted((standard_row(v) for v in latest.values()), key=lambda r: r["label_name"].lower())


FINAL = (DecisionStatus.GRANTED, DecisionStatus.CONDITIONAL, DecisionStatus.REJECTED)


def _certified_rows(db: Session) -> list[dict]:
    """Une usine est affichée si sa DERNIÈRE décision finale est GRANTED/CONDITIONAL et non expirée.

    Une décision CORRECTIONS_REQUESTED n'est pas finale : elle ne retire pas une certification déjà accordée.
    Un refus (REJECTED) plus récent retire l'usine de la liste, même si une ancienne décision l'avait certifiée.
    """
    today = date.today()
    decisions = (
        db.query(Decision)
        .options(joinedload(Decision.application).options(
                     joinedload(Application.factory),
                     joinedload(Application.standard_version).joinedload(StandardVersion.standard)),
                 joinedload(Decision.analysis))
        .filter(Decision.decision.in_(FINAL))
        .order_by(Decision.decided_at.desc(), Decision.id.desc())
        .all()
    )
    rows: dict[int, dict] = {}
    seen: set[int] = set()
    for d in decisions:  # la plus récente décision finale par usine
        factory = d.application.factory
        if factory.id in seen:
            continue
        seen.add(factory.id)
        if d.decision not in CERTIFIED or (d.valid_until is not None and d.valid_until < today):
            continue
        rows[factory.id] = {
            "id": factory.id,
            "factory_name": factory.name,
            "sector": factory.sector,
            "country": factory.country,
            "standard": d.application.standard_version.standard.name,
            "global_score": float(d.analysis.global_score) if d.analysis.global_score is not None else None,
            "awarded_at": d.decided_at.date().isoformat(),
            "decision": d.decision.value,
        }
    return sorted(rows.values(), key=lambda r: r["factory_name"].lower())


@router.get("/factories")
def public_factories(
    q: str = Query("", max_length=100),
    sector: str = Query("", max_length=100),
    country: str = Query("", max_length=100),
    db: Session = Depends(get_db),
):
    q = q.strip().lower()
    return [
        r for r in _certified_rows(db)
        if (not q or q in r["factory_name"].lower())
        and (not sector or r["sector"].lower() == sector.lower())
        and (not country or r["country"].lower() == country.lower())
    ]


@router.get("/rankings")
def public_rankings(db: Session = Depends(get_db)):
    """Certified factories ranked by score, one ranking per standard (bonus of the spec).

    Same factories as the directory: only a valid GRANTED or CONDITIONAL decision.
    Equal scores share the same rank (1, 2, 2, 4).
    """
    groups: dict[str, dict] = {}
    for row in _certified_rows(db):
        group = groups.setdefault(row["standard"], {"standard": row["standard"], "factories": []})
        group["factories"].append(row)
    rankings = []
    for group in groups.values():
        factories = sorted(group["factories"],
                           key=lambda r: (-(r["global_score"] or 0), r["factory_name"].lower()))
        previous_score, rank = None, 0
        for position, row in enumerate(factories, start=1):
            if row["global_score"] != previous_score:
                rank, previous_score = position, row["global_score"]
            row["rank"] = rank
        scores = [r["global_score"] for r in factories if r["global_score"] is not None]
        rankings.append({
            "standard": group["standard"],
            "factory_count": len(factories),
            "best_score": max(scores) if scores else None,
            "average_score": round(sum(scores) / len(scores), 2) if scores else None,
            "factories": factories,
        })
    return sorted(rankings, key=lambda g: g["standard"].lower())


@router.get("/factories/{factory_id}")
def public_factory(factory_id: int, db: Session = Depends(get_db)):
    for row in _certified_rows(db):
        if row["id"] == factory_id:
            return row
    raise HTTPException(404, "Factory not found")
