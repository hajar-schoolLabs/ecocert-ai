"""L'admin voit les demandes envoyées de toutes les usines (jamais les brouillons) ; l'usine n'y a pas accès."""
from datetime import datetime, timezone

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
# Old SQLite setup, kept as comments. SQLite ignores postgresql_where, so the
# partial unique index on document refused an old (superseded) + a new document.
# from sqlalchemy import create_engine
# from sqlalchemy.dialects.postgresql import JSONB
# from sqlalchemy.ext.compiler import compiles
# from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import sessionmaker

from app.api.routes import admin_applications
# from app.core.database import Base, get_db
from app.core.database import get_db
from app.core.dependencies import require_admin
from app.models import *  # noqa: F401,F403
from app.models.application import Application
from app.models.application_status_history import ApplicationStatusHistory
from app.models.document import Document
from app.models.enums import ApplicationStatus as AS, DocumentType as DT, StandardStatus, UserRole
from app.models.factory import Factory
from app.models.standard import Standard
from app.models.standard_version import StandardVersion
from app.models.user import User

# @compiles(JSONB, "sqlite")
# def _j(t, c, **kw):
#     return "JSON"
#
#
# engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
# Session = sessionmaker(bind=engine, autoflush=False)
state = {"admin": True}


def fake_admin():
    if not state["admin"]:
        raise HTTPException(403, "Admin account required")


# @pytest.fixture()
# def client():
#     state["admin"] = True
#     Base.metadata.drop_all(engine)
#     Base.metadata.create_all(engine)
#     db = Session()
@pytest.fixture()
def client(test_engine, db_session):
    """Runs on the ecocert_test PostgreSQL database (conftest.py), so the partial
    unique index on document (only active documents) works as in production."""
    state["admin"] = True
    Session = sessionmaker(bind=test_engine, autoflush=False)
    db = db_session
    admin = User(name="A", email="a@x.io", password_hash="x", role=UserRole.ADMIN)
    u1 = User(name="U1", email="u1@x.io", password_hash="x", role=UserRole.FACTORY)
    u2 = User(name="U2", email="u2@x.io", password_hash="x", role=UserRole.FACTORY)
    db.add_all([admin, u1, u2]); db.flush()
    std = Standard(name="Gold Eco Label", sector="cement", created_by=admin.id)
    db.add(std); db.flush()
    v = StandardVersion(standard_id=std.id, version_number=1, status=StandardStatus.PUBLISHED)
    db.add(v); db.flush()
    f1 = Factory(user_id=u1.id, name="Atlas Cement", sector="cement", country="Morocco")
    f2 = Factory(user_id=u2.id, name="Beta Plant", sector="cement", country="Spain")
    db.add_all([f1, f2]); db.flush()
    now = datetime.now(timezone.utc)
    sent = Application(factory_id=f1.id, standard_version_id=v.id, status=AS.PENDING, submitted_at=now)
    draft = Application(factory_id=f2.id, standard_version_id=v.id, status=AS.DRAFT)
    db.add_all([sent, draft]); db.flush()
    db.add_all([
        Document(application_id=sent.id, document_type=DT.EMISSION, original_filename="old.pdf", storage_key="k1",
                 mime_type="application/pdf", size_bytes=10, sha256="a" * 64, superseded_at=now),
        Document(application_id=sent.id, document_type=DT.EMISSION, original_filename="new.pdf", storage_key="k2",
                 mime_type="application/pdf", size_bytes=10, sha256="b" * 64),
        ApplicationStatusHistory(application_id=sent.id, from_status=AS.DRAFT, to_status=AS.PENDING,
                                 changed_by=u1.id, reason="Submitted by the factory"),
    ])
    # db.commit(); db.close()
    db.commit()  # db_session is closed and cleaned by conftest.py
    app = FastAPI()
    app.include_router(admin_applications.router, prefix="/api/admin/applications")

    def _db():
        s = Session()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[require_admin] = fake_admin
    return TestClient(app)


def test_admin_sees_submitted_not_drafts(client):
    rows = client.get("/api/admin/applications").json()
    assert [r["factory"]["name"] for r in rows] == ["Atlas Cement"]  # le brouillon de Beta Plant est privé
    r = rows[0]
    assert r["status"] == "PENDING" and r["standard_name"] == "Gold Eco Label" and r["documents_count"] == 1
    assert r["submitted_at"] is not None


def test_filters(client):
    assert len(client.get("/api/admin/applications?status=PENDING").json()) == 1
    assert client.get("/api/admin/applications?status=CERTIFIED").json() == []
    assert len(client.get("/api/admin/applications?q=atlas").json()) == 1
    assert client.get("/api/admin/applications?q=zzz").json() == []


def test_detail_active_documents_and_history(client):
    app_id = client.get("/api/admin/applications").json()[0]["id"]
    d = client.get(f"/api/admin/applications/{app_id}").json()
    assert [x["original_filename"] for x in d["documents"]] == ["new.pdf"]  # l'ancien fichier remplacé est masqué
    assert d["status_history"][0]["to_status"] == "PENDING"
    assert "storage_key" not in d["documents"][0] and "sha256" not in d["documents"][0]


def test_draft_detail_is_404_and_factory_is_refused(client):
    draft_id = 2
    assert client.get(f"/api/admin/applications/{draft_id}").status_code == 404
    state["admin"] = False
    assert client.get("/api/admin/applications").status_code == 403


def test_admin_download_document_file(client, db_session):
    from pathlib import Path
    from app.core.config import settings

    state["admin"] = True
    app_id = client.get("/api/admin/applications").json()[0]["id"]
    doc = db_session.query(Document).filter(Document.application_id == app_id, Document.superseded_at == None).first()

    target_path = Path(settings.UPLOAD_DIR) / doc.storage_key
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_bytes(b"%PDF-1.4 test document content")

    resp = client.get(f"/api/admin/applications/{app_id}/documents/{doc.id}/file")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert "inline" in resp.headers["content-disposition"]
    assert resp.content == b"%PDF-1.4 test document content"

    # Unauthorized if not admin
    state["admin"] = False
    assert client.get(f"/api/admin/applications/{app_id}/documents/{doc.id}/file").status_code == 403
    state["admin"] = True


def test_admin_download_report_pdf(client, db_session):
    import json
    from app.models.analysis import Analysis
    from app.models.enums import AnalysisStatus, Recommendation

    state["admin"] = True
    app_id = client.get("/api/admin/applications").json()[0]["id"]

    # Before analysis exists -> 404
    assert client.get(f"/api/admin/applications/{app_id}/report/pdf").status_code == 404

    # Add an analysis with report
    admin = db_session.query(User).filter(User.role == UserRole.ADMIN).first()
    report_data = {
        "factory_summary": "Atlas Cement is an industrial plant.",
        "score": 85.0,
        "recommendation": "FAVORABLE",
        "analysis": ["Low dust emissions", "Proper water treatment"],
        "compliant_pollutants": ["CO2", "SO2"],
        "non_compliant_pollutants": [],
        "permit_status": "VALID",
        "inspection_status": "CONFORMING",
        "conclusion": "Facility complies with all standards.",
    }
    analysis = Analysis(
        application_id=app_id,
        attempt_number=1,
        triggered_by=admin.id,
        status=AnalysisStatus.COMPLETED,
        global_score=85.0,
        recommendation=Recommendation.FAVORABLE,
        report=json.dumps(report_data),
    )
    db_session.add(analysis)
    db_session.commit()

    resp = client.get(f"/api/admin/applications/{app_id}/report/pdf")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert "attachment" in resp.headers["content-disposition"]
    assert resp.content.startswith(b"%PDF-1.4")

    # Unauthorized if not admin
    state["admin"] = False
    assert client.get(f"/api/admin/applications/{app_id}/report/pdf").status_code == 403
    state["admin"] = True

