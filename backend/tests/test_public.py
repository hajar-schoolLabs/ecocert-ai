# """Tests des routes publiques (SQLite en mémoire, sans authentification)."""
"""Public routes tests, without authentication, on the ecocert_test PostgreSQL
database of conftest.py (built with the Alembic migrations, like production)."""
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
# Old SQLite setup, kept as comments: SQLite ignores the partial indexes and
# the JSONB type of the real schema, so it does not test what production runs.
# from sqlalchemy import create_engine
# from sqlalchemy.dialects.postgresql import JSONB
# from sqlalchemy.ext.compiler import compiles
# from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import sessionmaker

from app.api.routes import public
# from app.core.database import Base, get_db
from app.core.database import get_db
from app.models import *  # noqa: F401,F403
from app.models.analysis import Analysis
from app.models.application import Application
from app.models.criterion import Criterion
from app.models.decision import Decision
from app.models.enums import AnalysisStatus, DecisionStatus, DocumentType as DT, StandardStatus, UserRole
from app.models.factory import Factory
from app.models.required_document import RequiredDocument
from app.models.standard import Standard
from app.models.standard_version import StandardVersion
from app.models.user import User


# @compiles(JSONB, "sqlite")
# def _jsonb_sqlite(type_, compiler, **kw):
#     return "JSON"
#
#
# engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)  # jamais la base de l'équipe
# SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


# @pytest.fixture()
# def client():
#     Base.metadata.drop_all(engine)
#     Base.metadata.create_all(engine)
#     db = SessionLocal()
@pytest.fixture()
def client(test_engine, db_session):
    """ecocert_test is never the team database; db_session empties it after each test."""
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    db = db_session
    admin = User(name="A", email="a@x.io", password_hash="x", role=UserRole.ADMIN)
    users = [User(name=f"U{i}", email=f"u{i}@x.io", password_hash="x", role=UserRole.FACTORY) for i in range(6)]
    db.add_all([admin, *users]); db.flush()
    cement = Standard(name="Gold Eco Label", sector="cement", description="d", created_by=admin.id)
    steel = Standard(name="Draft Only", sector="steel", created_by=admin.id)
    db.add_all([cement, steel]); db.flush()
    v1 = StandardVersion(standard_id=cement.id, version_number=1, status=StandardStatus.CLOSED)
    v2 = StandardVersion(standard_id=cement.id, version_number=2, status=StandardStatus.PUBLISHED)
    vd = StandardVersion(standard_id=steel.id, version_number=1, status=StandardStatus.DRAFT)
    db.add_all([v1, v2, vd]); db.flush()
    db.add_all([
        Criterion(standard_version_id=v2.id, code="NOx", label="NOx", operator="<=", threshold_value=600,
                  unit="mg/Nm3", comparison_basis="mean", weight=50, is_blocking=False),
        Criterion(standard_version_id=v2.id, code="PM", label="PM", operator="<=", threshold_value=50,
                  unit="mg/Nm3", comparison_basis="mean", weight=50, is_blocking=False),
        RequiredDocument(standard_version_id=v2.id, document_type=DT.EMISSION, is_required=True),
        RequiredDocument(standard_version_id=v2.id, document_type=DT.SENSORS, is_required=False),
    ])
    facs = [
        Factory(user_id=users[0].id, name="Atlas Plant", sector="cement", country="Morocco"),
        Factory(user_id=users[1].id, name="Refused Plant", sector="cement", country="Morocco"),
        Factory(user_id=users[2].id, name="Expired Plant", sector="steel", country="Spain"),
        Factory(user_id=users[3].id, name="No Decision", sector="steel", country="Spain"),
        Factory(user_id=users[4].id, name="Revoked Plant", sector="cement", country="Morocco"),
        Factory(user_id=users[5].id, name="Corrections Plant", sector="cement", country="Morocco"),
    ]
    db.add_all(facs); db.flush()

    def decide(factory, status, valid_until=None, days_ago=0, version=v2):
        # SQLite ignore le « WHERE » de l'index partiel : une seule demande par (usine, version) dans ces tests
        app = Application(factory_id=factory.id, standard_version_id=version.id)
        db.add(app); db.flush()
        an = Analysis(application_id=app.id, attempt_number=1, triggered_by=admin.id,
                      status=AnalysisStatus.COMPLETED, global_score=90)
        db.add(an); db.flush()
        db.add(Decision(application_id=app.id, analysis_id=an.id, decided_by=admin.id, decision=status,
                        justification="j", valid_until=valid_until,
                        decided_at=datetime.now(timezone.utc) - timedelta(days=days_ago)))

    decide(facs[0], DecisionStatus.GRANTED)
    decide(facs[1], DecisionStatus.REJECTED)
    decide(facs[2], DecisionStatus.GRANTED, date.today() - timedelta(days=1))
    decide(facs[4], DecisionStatus.GRANTED, days_ago=30)   # certifiée, puis refusée plus tard -> masquée
    decide(facs[4], DecisionStatus.REJECTED, days_ago=1, version=v1)
    decide(facs[5], DecisionStatus.GRANTED, days_ago=30)   # certifiée, puis nouvelle demande à corriger -> reste affichée
    decide(facs[5], DecisionStatus.CORRECTIONS_REQUESTED, days_ago=1, version=v1)
    # db.commit(); db.close()
    db.commit()  # db_session is closed and emptied by conftest.py

    app = FastAPI()
    app.include_router(public.router, prefix="/api/public")

    def _db():
        s = SessionLocal()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _db
    return TestClient(app)


def test_standards_only_latest_published(client):
    rows = client.get("/api/public/standards").json()
    assert len(rows) == 1  # la norme « Draft Only » n'apparaît pas
    r = rows[0]
    assert r["label_name"] == "Gold Eco Label" and r["version_number"] == 2 and r["sector"] == "cement"
    assert r["thresholds"] == {"NOx": 600.0, "PM": 50.0}
    assert r["required_documents"] == ["EMISSION"]  # SENSORS est optionnel


def test_factories_only_certified_and_valid(client):
    rows = client.get("/api/public/factories").json()
    # ni refusée, ni expirée, ni sans décision, ni révoquée par un refus plus récent ; « corrections demandées » ne révoque pas
    assert [r["factory_name"] for r in rows] == ["Atlas Plant", "Corrections Plant"]
    r = rows[0]
    assert r["standard"] == "Gold Eco Label" and r["global_score"] == 90.0 and r["decision"] == "GRANTED"
    assert r["awarded_at"] == date.today().isoformat()
    assert set(r) == {"id", "factory_name", "sector", "country", "standard", "global_score", "awarded_at", "decision"}


def test_factory_filters_and_detail(client):
    assert client.get("/api/public/factories?q=atl").json()[0]["factory_name"] == "Atlas Plant"
    assert client.get("/api/public/factories?q=zzz").json() == []
    assert len(client.get("/api/public/factories?sector=CEMENT&country=morocco").json()) == 2
    assert client.get("/api/public/factories?sector=steel").json() == []
    fid = client.get("/api/public/factories").json()[0]["id"]
    assert client.get(f"/api/public/factories/{fid}").json()["factory_name"] == "Atlas Plant"
    assert client.get("/api/public/factories/9999").status_code == 404
    assert client.get("/api/public/factories/2").status_code == 404  # usine dont la demande est refusée


def test_rankings_group_the_certified_factories_by_standard(client):
    rankings = client.get("/api/public/rankings").json()
    assert [g["standard"] for g in rankings] == ["Gold Eco Label"]
    group = rankings[0]
    assert group["factory_count"] == 2 and group["best_score"] == 90.0 and group["average_score"] == 90.0
    # Same score: same rank, then by name
    assert [(r["factory_name"], r["rank"]) for r in group["factories"]] == [
        ("Atlas Plant", 1), ("Corrections Plant", 1)]


def test_rankings_order_by_score_with_shared_ranks(monkeypatch):
    rows = [
        {"factory_name": name, "standard": standard, "global_score": score}
        for name, standard, score in [("B", "Gold", 80.0), ("A", "Gold", 92.0), ("C", "Gold", 80.0),
                                      ("D", "Gold", 70.0), ("E", "Green", 95.0)]
    ]
    monkeypatch.setattr(public, "_certified_rows", lambda db: [dict(r) for r in rows])
    rankings = public.public_rankings(db=None)
    assert [g["standard"] for g in rankings] == ["Gold", "Green"]
    assert [(r["factory_name"], r["rank"]) for r in rankings[0]["factories"]] == [
        ("A", 1), ("B", 2), ("C", 2), ("D", 4)]
    assert rankings[0]["average_score"] == 80.5
