from types import SimpleNamespace
from datetime import datetime, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.dependencies import get_current_user
from app.core.database import get_db
from app.models.enums import UserRole
# from app.api.routes import auth, demandes, standards
from app.api.routes import applications, auth, standards  # /api/demandes was replaced by /api/applications


app = FastAPI()
app.include_router(auth.router, prefix="/api/auth")
app.include_router(standards.router, prefix="/api/standards")
# app.include_router(demandes.router, prefix="/api/demandes")
app.include_router(applications.applications_router, prefix="/api/applications")
client = TestClient(app)


@pytest.fixture(autouse=True)
def clear_dependency_overrides():
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()


def fake_db():
    yield SimpleNamespace()


def test_current_user_requires_authentication():
    response = client.get("/api/auth/me")

    assert response.status_code == 401


@pytest.mark.parametrize("role", [UserRole.ADMIN, UserRole.FACTORY])
def test_current_user_returns_public_profile_for_each_role(role):
    user = SimpleNamespace(
        id=7,
        name="EcoCert User",
        email="user@example.test",
        role=role,
        password_hash="must not be exposed",
    )
    app.dependency_overrides[get_current_user] = lambda: user

    response = client.get("/api/auth/me")

    assert response.status_code == 200
    assert response.json() == {
        "id": 7,
        "name": "EcoCert User",
        "email": "user@example.test",
        "role": role.value,
    }


def test_admin_can_create_standard(monkeypatch):
    admin = SimpleNamespace(id=2, role=UserRole.ADMIN, is_active=True)
    app.dependency_overrides[get_current_user] = lambda: admin
    app.dependency_overrides[get_db] = fake_db
    created_at = datetime.now(timezone.utc)
    monkeypatch.setattr(
        standards.standard_service,
        "create_standard",
        lambda *args: SimpleNamespace(
            id=3,
            name="Air quality",
            sector="Industry",
            description=None,
            created_by=admin.id,
            created_at=created_at,
            versions=[],
        ),
    )

    response = client.post(
        "/api/standards/",
        data={"name": "Air quality", "sector": "Industry"},
        files={"regulation_pdf": ("regulation.pdf", b"%PDF-test", "application/pdf")},
    )

    assert response.status_code == 201
    assert response.json()["name"] == "Air quality"


def test_factory_cannot_create_standard():
    factory = SimpleNamespace(id=4, role=UserRole.FACTORY, is_active=True)
    app.dependency_overrides[get_current_user] = lambda: factory
    app.dependency_overrides[get_db] = fake_db

    response = client.post(
        "/api/standards/",
        data={"name": "Air quality", "sector": "Industry"},
        files={"regulation_pdf": ("regulation.pdf", b"%PDF-test", "application/pdf")},
    )

    assert response.status_code == 403


def test_admin_cannot_access_factory_application_list():
    admin = SimpleNamespace(id=2, role=UserRole.ADMIN, is_active=True)
    app.dependency_overrides[get_current_user] = lambda: admin
    app.dependency_overrides[get_db] = fake_db

    # response = client.get("/api/demandes/")
    response = client.get("/api/applications")

    assert response.status_code == 403
