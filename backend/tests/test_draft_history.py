"""A draft is private to the factory: it writes no history row and the admin never sees it."""
from datetime import datetime, timezone

import pytest

from app.core.security import hash_password
from app.models.application import Application
from app.models.application_status_history import ApplicationStatusHistory
from app.models.enums import ApplicationStatus as AS
from app.models.enums import StandardStatus, UserRole
from app.models.factory import Factory
from app.models.standard import Standard
from app.models.standard_version import StandardVersion
from app.models.user import User
from app.services import factory_application_service as service
from app.services.application_service import create_draft


@pytest.fixture
def factory(db_session, admin) -> Factory:
    owner = User(name="Atlas", email="atlas@example.com",
                 password_hash=hash_password("Password123!"), role=UserRole.FACTORY)
    db_session.add(owner)
    db_session.flush()
    row = Factory(user_id=owner.id, name="Atlas Cement", sector="Cement", country="Morocco")
    standard = Standard(name="EHS Cement", sector="Cement", created_by=admin.id)
    db_session.add_all([row, standard])
    db_session.flush()
    db_session.add(StandardVersion(standard_id=standard.id, version_number=1,
                                   status=StandardStatus.PUBLISHED, extracted_criteria={},
                                   validated_by=admin.id, published_at=datetime.now(timezone.utc)))
    db_session.commit()
    return row


def history(db, application_id):
    return [(h.from_status, h.to_status) for h in
            db.query(ApplicationStatusHistory).filter_by(application_id=application_id)
            .order_by(ApplicationStatusHistory.id)]


def version_id(db):
    return db.query(StandardVersion.id).scalar()


def test_a_draft_writes_no_history_and_the_submission_starts_it(db_session, factory):
    draft = create_draft(db_session, user_id=factory.user_id, standard_version_id=version_id(db_session))
    assert history(db_session, draft.id) == []

    service.submit_application(db_session, factory, draft.id)

    assert history(db_session, draft.id) == [(None, AS.PENDING)]


def test_the_admin_sees_no_draft_and_no_draft_in_the_history(
    client, login, admin, db_session, factory,
):
    draft = create_draft(db_session, user_id=factory.user_id, standard_version_id=version_id(db_session))
    headers = login(admin.email)
    assert client.get("/api/admin/applications", headers=headers).json() == []
    assert client.get(f"/api/admin/applications/{draft.id}", headers=headers).status_code == 404

    # Rows written before the rule (None -> DRAFT, DRAFT -> PENDING) are hidden
    db_session.add_all([
        ApplicationStatusHistory(application_id=draft.id, from_status=None, to_status=AS.DRAFT,
                                 changed_by=factory.user_id, reason="Draft created"),
        ApplicationStatusHistory(application_id=draft.id, from_status=AS.DRAFT, to_status=AS.PENDING,
                                 changed_by=factory.user_id, reason="Submitted by the factory"),
    ])
    row = db_session.get(Application, draft.id)
    row.status, row.submitted_at = AS.PENDING, datetime.now(timezone.utc)
    db_session.commit()

    detail = client.get(f"/api/admin/applications/{draft.id}", headers=headers).json()
    assert [(h["from_status"], h["to_status"]) for h in detail["status_history"]] == [(None, "PENDING")]
    factory_view = service.get_history(db_session, factory, draft.id)
    assert [(h["from_status"], h["to_status"]) for h in factory_view] == [(None, AS.PENDING)]
