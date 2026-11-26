"""Closing a published standard version (admin button "Close this version")."""
from datetime import datetime, timezone

import pytest

from app.models.enums import StandardStatus
from app.models.standard import Standard
from app.models.standard_version import StandardVersion


@pytest.fixture
def version(db_session, admin) -> StandardVersion:
    standard = Standard(name="EHS Cement", sector="Cement", created_by=admin.id)
    db_session.add(standard)
    db_session.flush()
    row = StandardVersion(standard_id=standard.id, version_number=1,
                          status=StandardStatus.PUBLISHED, extracted_criteria={"pollutants": {}},
                          validated_by=admin.id, published_at=datetime.now(timezone.utc))
    db_session.add(row)
    db_session.commit()
    return row


def close_url(version):
    return f"/api/standards/{version.standard_id}/versions/{version.version_number}/close"


def test_the_admin_closes_a_published_version(client, login, admin, db_session, version):
    response = client.post(close_url(version), headers=login(admin.email))
    assert response.status_code == 200
    assert response.json()["status"] == "CLOSED"
    db_session.expire_all()
    assert db_session.get(StandardVersion, version.id).status == StandardStatus.CLOSED


def test_a_closed_version_cannot_be_closed_again(client, login, admin, version):
    headers = login(admin.email)
    client.post(close_url(version), headers=headers)
    assert client.post(close_url(version), headers=headers).status_code == 409


def test_a_closed_version_is_no_longer_offered_to_factories(
    client, login, admin, register_and_login, version,
):
    factory = register_and_login("factory@example.com")
    offered = lambda: [item["id"] for item in client.get("/api/standards/published", headers=factory).json()]
    assert version.id in offered()
    client.post(close_url(version), headers=login(admin.email))
    assert version.id not in offered()


def test_a_factory_cannot_close_a_version(client, register_and_login, version):
    factory = register_and_login("factory@example.com")
    assert client.post(close_url(version), headers=factory).status_code == 403
