from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.models.application import Application
from app.models.application_status_history import ApplicationStatusHistory
from app.models.enums import ApplicationStatus, StandardStatus
from app.models.factory import Factory
from app.models.standard_version import StandardVersion
from app.services.application_service import (
    ACTIVE_APPLICATION_INDEX,
    create_draft,
)


def make_db(
    *,
    factory=SimpleNamespace(id=12),
    standard_version=SimpleNamespace(status=StandardStatus.PUBLISHED),
    existing_application=None,
):
    db = MagicMock()
    added_records = []
    factory_query = MagicMock()
    factory_query.filter.return_value.first.return_value = factory
    version_query = MagicMock()
    version_query.filter.return_value.first.return_value = standard_version
    application_query = MagicMock()
    application_query.filter.return_value.first.return_value = existing_application
    queries = {
        Factory: factory_query,
        StandardVersion: version_query,
        Application: application_query,
    }
    db.query.side_effect = queries.__getitem__
    db.add.side_effect = added_records.append

    def flush():
        for record in added_records:
            if isinstance(record, Application):
                record.id = 73

    db.flush.side_effect = flush
    return db, added_records


def test_create_draft_records_application_and_initial_history():
    db, added_records = make_db()

    application = create_draft(db, user_id=5, standard_version_id=9)

    assert application.id == 73
    assert application.factory_id == 12
    assert application.standard_version_id == 9
    assert application.status == ApplicationStatus.DRAFT
    assert application.submitted_at is None
    assert len(added_records) == 2
    history = added_records[1]
    assert isinstance(history, ApplicationStatusHistory)
    assert history.application_id == application.id
    assert history.from_status is None
    assert history.to_status == ApplicationStatus.DRAFT
    assert history.changed_by == 5
    assert history.reason
    db.commit.assert_called_once_with()
    db.refresh.assert_called_once_with(application)


@pytest.mark.parametrize(
    ("factory", "standard_version", "expected_status"),
    [
        (None, SimpleNamespace(status=StandardStatus.PUBLISHED), 403),
        (SimpleNamespace(id=12), None, 404),
        (SimpleNamespace(id=12), SimpleNamespace(status=StandardStatus.DRAFT), 409),
    ],
)
def test_create_draft_rejects_missing_factory_or_unpublished_version(
    factory,
    standard_version,
    expected_status,
):
    db, added_records = make_db(
        factory=factory,
        standard_version=standard_version,
    )

    with pytest.raises(HTTPException) as exc_info:
        create_draft(db, user_id=5, standard_version_id=9)

    assert exc_info.value.status_code == expected_status
    assert not added_records
    db.commit.assert_not_called()


def test_create_draft_rejects_existing_active_application():
    db, added_records = make_db(
        existing_application=SimpleNamespace(id=73),
    )

    with pytest.raises(HTTPException) as exc_info:
        create_draft(db, user_id=5, standard_version_id=9)

    assert exc_info.value.status_code == 409
    assert not added_records
    db.commit.assert_not_called()


def test_create_draft_rolls_back_concurrent_unique_conflict():
    db, added_records = make_db()
    db.commit.side_effect = IntegrityError(
        "INSERT",
        {},
        SimpleNamespace(
            diag=SimpleNamespace(constraint_name=ACTIVE_APPLICATION_INDEX)
        ),
    )

    with pytest.raises(HTTPException) as exc_info:
        create_draft(db, user_id=5, standard_version_id=9)

    assert exc_info.value.status_code == 409
    assert len(added_records) == 2
    db.rollback.assert_called_once_with()
    db.refresh.assert_not_called()


def test_create_draft_rolls_back_unexpected_history_error():
    db, added_records = make_db()

    def add_record(record):
        if isinstance(record, ApplicationStatusHistory):
            raise RuntimeError("history write failed")
        added_records.append(record)

    db.add.side_effect = add_record

    with pytest.raises(RuntimeError, match="history write failed"):
        create_draft(db, user_id=5, standard_version_id=9)

    assert len(added_records) == 1
    db.rollback.assert_called_once_with()
    db.commit.assert_not_called()
