from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.core.database import get_db
from app.core.dependencies import get_current_user, require_admin
from app.main import app
# from app.models.enums import StandardStatus, UserRole
from app.models.enums import UserRole  # StandardStatus was unused
from app.api.routes import standards as standards_routes


client = TestClient(app)
fake_admin = SimpleNamespace(id=1, role=UserRole.ADMIN, is_active=True)
fake_factory = SimpleNamespace(id=2, role=UserRole.FACTORY, is_active=True)


def fake_db():
    yield SimpleNamespace()


@pytest.fixture(autouse=True)
def clear_dependency_overrides():
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()


def standard_payload():
    return {
        "id": 1,
        "name": "Industrial Standard",
        "description": "Test standard",
        "sector": "cement",
        "created_by": 1,
        "created_at": datetime.now(timezone.utc),
        "versions": [],
    }


def test_list_requires_authentication():
    response = client.get("/api/standards/")

    assert response.status_code == 401


def test_factory_cannot_create_standard():
    app.dependency_overrides[get_db] = fake_db
    app.dependency_overrides[get_current_user] = lambda: fake_factory

    response = client.post(
        "/api/standards/",
        data={"name": "Test", "sector": "cement"},
        files={"regulation_pdf": ("regulation.pdf", b"%PDF-test", "application/pdf")},
    )

    assert response.status_code == 403


def test_list_standards_returns_service_result(monkeypatch):
    app.dependency_overrides[get_db] = fake_db
    app.dependency_overrides[get_current_user] = lambda: fake_factory
    monkeypatch.setattr(
        standards_routes.standard_service,
        "list_standards",
        lambda db, skip, limit: [SimpleNamespace(**standard_payload())],
    )

    response = client.get("/api/standards/?skip=0&limit=10")

    assert response.status_code == 200
    assert response.json()[0]["name"] == "Industrial Standard"


def test_list_rejects_invalid_limit():
    app.dependency_overrides[get_db] = fake_db
    app.dependency_overrides[get_current_user] = lambda: fake_factory

    response = client.get("/api/standards/?limit=0")

    assert response.status_code == 422


def test_add_version_rejects_invalid_scoring_rules():
    app.dependency_overrides[get_db] = fake_db
    app.dependency_overrides[require_admin] = lambda: fake_admin

    response = client.post(
        "/api/standards/1/versions",
        data={"scoring_rules": "{invalid"},
        files={"regulation_pdf": ("regulation.pdf", b"%PDF-test", "application/pdf")},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "scoring_rules must be valid JSON"


@pytest.mark.parametrize(
    ("optional_fields", "expected_weight", "expected_blocking"),
    [
        ({}, None, None),
        ({"weight": 20, "is_blocking": False}, 20, False),
    ],
)
def test_replace_criteria_saves_with_and_without_optional_fields(
    monkeypatch,
    optional_fields,
    expected_weight,
    expected_blocking,
):
    app.dependency_overrides[get_db] = fake_db
    app.dependency_overrides[require_admin] = lambda: fake_admin
    saved_criterion = SimpleNamespace(
        id=1,
        standard_version_id=1,
        code="PM",
        label="Particulate matter",
        operator="<=",
        threshold_value=25,
        unit="mg/Nm3",
        comparison_basis="Daily average",
        weight=expected_weight,
        is_blocking=expected_blocking,
    )
    captured = {}

    def replace(db, standard_id, version_number, criteria):
        captured["criteria"] = criteria
        return [saved_criterion]

    monkeypatch.setattr(
        standards_routes.standard_service,
        "replace_validated_criteria",
        replace,
    )

    criterion = {
        "code": "PM",
        "label": "Particulate matter",
        "operator": "<=",
        "threshold_value": 25,
        "unit": "mg/Nm3",
        "comparison_basis": "Daily average",
        **optional_fields,
    }
    response = client.put(
        "/api/standards/1/versions/1/criteria",
        json={"criteria": [criterion]},
    )

    assert response.status_code == 200
    assert captured["criteria"][0].weight == expected_weight
    assert captured["criteria"][0].is_blocking is expected_blocking
    expected_weight_json = (
        None if expected_weight is None else str(expected_weight)
    )
    assert response.json()[0]["weight"] == expected_weight_json
    assert response.json()[0]["is_blocking"] is expected_blocking


@pytest.mark.parametrize(
    ("method", "path", "kwargs"),
    [
        ("get", "/api/standards/1/versions/1", {}),
        ("get", "/api/standards/1/versions/1/pdf", {}),
        (
            "put",
            "/api/standards/1/versions/1/criteria",
            {"json": {"criteria": []}},
        ),
        (
            "post",
            "/api/agents/standards/1/versions/1/extract-criteria",
            {},
        ),
        ("delete", "/api/standards/1", {}),
    ],
)
def test_admin_workflow_routes_require_authentication(method, path, kwargs):
    app.dependency_overrides[get_db] = fake_db

    response = getattr(client, method)(path, **kwargs)

    assert response.status_code == 401


@pytest.mark.parametrize(
    ("method", "path", "kwargs"),
    [
        ("get", "/api/standards/1/versions/1", {}),
        ("get", "/api/standards/1/versions/1/pdf", {}),
        (
            "put",
            "/api/standards/1/versions/1/criteria",
            {"json": {"criteria": []}},
        ),
        (
            "post",
            "/api/agents/standards/1/versions/1/extract-criteria",
            {},
        ),
        ("delete", "/api/standards/1", {}),
    ],
)
def test_admin_workflow_routes_reject_factory_role(method, path, kwargs):
    app.dependency_overrides[get_db] = fake_db
    app.dependency_overrides[get_current_user] = lambda: fake_factory

    response = getattr(client, method)(path, **kwargs)

    assert response.status_code == 403
