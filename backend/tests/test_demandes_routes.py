from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.main import app
from app.models.enums import ApplicationStatus, UserRole
from app.api.routes import demandes as demandes_routes


client = TestClient(app)
fake_factory = SimpleNamespace(id=5, role=UserRole.FACTORY, is_active=True)
fake_admin = SimpleNamespace(id=1, role=UserRole.ADMIN, is_active=True)


def fake_db():
    yield SimpleNamespace()


@pytest.fixture(autouse=True)
def clear_dependency_overrides():
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()


def test_create_draft_requires_authentication():
    response = client.post(
        "/api/demandes/",
        json={"standard_version_id": 3},
    )

    assert response.status_code == 401


def test_non_factory_cannot_create_draft():
    app.dependency_overrides[get_db] = fake_db
    app.dependency_overrides[get_current_user] = lambda: fake_admin

    response = client.post(
        "/api/demandes/",
        json={"standard_version_id": 3},
    )

    assert response.status_code == 403


def test_create_draft_returns_application(monkeypatch):
    app.dependency_overrides[get_db] = fake_db
    app.dependency_overrides[get_current_user] = lambda: fake_factory
    application = SimpleNamespace(
        id=19,
        factory_id=12,
        standard_version_id=3,
        status=ApplicationStatus.DRAFT,
        created_at=datetime.now(timezone.utc),
        submitted_at=None,
    )
    service_call = {}

    def create_draft(db, user_id, standard_version_id):
        service_call.update(
            db=db,
            user_id=user_id,
            standard_version_id=standard_version_id,
        )
        return application

    monkeypatch.setattr(
        demandes_routes.application_service,
        "create_draft",
        create_draft,
    )

    response = client.post(
        "/api/demandes/",
        json={"standard_version_id": 3},
    )

    assert response.status_code == 201
    response_data = response.json()
    assert response_data["id"] == 19
    assert response_data["factory_id"] == 12
    assert response_data["standard_version_id"] == 3
    assert response_data["status"] == "DRAFT"
    assert datetime.fromisoformat(
        response_data["created_at"].replace("Z", "+00:00")
    ) == application.created_at
    assert response_data["submitted_at"] is None
    assert service_call["user_id"] == fake_factory.id
    assert service_call["standard_version_id"] == 3


def test_create_draft_rejects_factory_id_in_request(monkeypatch):
    app.dependency_overrides[get_db] = fake_db
    app.dependency_overrides[get_current_user] = lambda: fake_factory
    monkeypatch.setattr(
        demandes_routes.application_service,
        "create_draft",
        lambda *args: pytest.fail("service should not run for invalid input"),
    )

    response = client.post(
        "/api/demandes/",
        json={"standard_version_id": 3, "factory_id": 99},
    )

    assert response.status_code == 422
