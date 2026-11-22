"""Factory requests API (/api/applications): the checks of the old /api/demandes tests.

Same behaviours as tests/test_demandes_routes.py (now commented), on the real
ecocert_test database instead of mocks.
"""
from datetime import datetime, timezone

import pytest

from app.models.enums import StandardStatus
from app.models.standard import Standard
from app.models.standard_version import StandardVersion

URL = "/api/applications"


@pytest.fixture
def versions(db_session, admin):
    """Two published versions and one draft version."""
    standard = Standard(name="EHS Cement", sector="Cement", created_by=admin.id)
    db_session.add(standard)
    db_session.flush()
    rows = [StandardVersion(standard_id=standard.id, version_number=n, status=status,
                            extracted_criteria={}, validated_by=admin.id,
                            published_at=datetime.now(timezone.utc) if status == StandardStatus.PUBLISHED else None)
            for n, status in ((1, StandardStatus.PUBLISHED), (2, StandardStatus.PUBLISHED), (3, StandardStatus.DRAFT))]
    db_session.add_all(rows)
    db_session.commit()
    return rows


def test_create_requires_a_signed_in_factory(client, login, admin, versions):
    body = {"standard_version_id": versions[0].id}
    assert client.post(URL, json=body).status_code == 401
    assert client.post(URL, json=body, headers=login(admin.email)).status_code == 403


def test_create_returns_a_draft_of_the_factory(client, register_and_login, versions):
    response = client.post(URL, json={"standard_version_id": versions[0].id},
                           headers=register_and_login("atlas@example.com"))

    assert response.status_code == 201, response.text
    data = response.json()
    assert data["status"] == "DRAFT"
    assert data["standard_version_id"] == versions[0].id
    assert data["submitted_at"] is None


def test_create_refuses_a_factory_id_in_the_request(client, register_and_login, versions):
    response = client.post(URL, json={"standard_version_id": versions[0].id, "factory_id": 99},
                           headers=register_and_login("atlas@example.com"))
    assert response.status_code == 422


def test_create_refuses_an_unpublished_version_and_a_duplicate(client, register_and_login, versions):
    headers = register_and_login("atlas@example.com")
    assert client.post(URL, json={"standard_version_id": versions[2].id}, headers=headers).status_code in (404, 409, 422)
    assert client.post(URL, json={"standard_version_id": versions[0].id}, headers=headers).status_code == 201
    assert client.post(URL, json={"standard_version_id": versions[0].id}, headers=headers).status_code == 409


def test_list_requires_a_signed_in_factory(client, login, admin):
    assert client.get(URL).status_code == 401
    assert client.get(URL, headers=login(admin.email)).status_code == 403


def test_list_returns_only_the_own_requests_newest_first(client, register_and_login, versions):
    first = register_and_login("first@example.com")
    second = register_and_login("second@example.com")
    ids = [client.post(URL, json={"standard_version_id": v.id}, headers=first).json()["id"]
           for v in versions[:2]]
    other = client.post(URL, json={"standard_version_id": versions[0].id}, headers=second).json()["id"]

    listed = [row["id"] for row in client.get(URL, headers=first).json()]

    assert listed == sorted(ids, reverse=True)
    assert other not in listed


def test_detail_requires_a_signed_in_factory(client, login, admin, register_and_login, versions):
    app_id = client.post(URL, json={"standard_version_id": versions[0].id},
                         headers=register_and_login("atlas@example.com")).json()["id"]
    assert client.get(f"{URL}/{app_id}").status_code == 401
    assert client.get(f"{URL}/{app_id}", headers=login(admin.email)).status_code == 403


def test_detail_returns_the_own_request_and_404_otherwise(client, register_and_login, versions):
    first = register_and_login("first@example.com")
    second = register_and_login("second@example.com")
    app_id = client.post(URL, json={"standard_version_id": versions[0].id}, headers=first).json()["id"]

    assert client.get(f"{URL}/{app_id}", headers=first).json()["id"] == app_id
    assert client.get(f"{URL}/{app_id}", headers=second).status_code == 404
    assert client.get(f"{URL}/999999", headers=first).status_code == 404
