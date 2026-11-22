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
# from app.services.application_service import (
#     ACTIVE_APPLICATION_INDEX,
#     create_draft,
#     get_application,
#     list_applications,
# )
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
    # assert len(added_records) == 2
    # history = added_records[1]
    # assert isinstance(history, ApplicationStatusHistory)
    # assert history.application_id == application.id
    # assert history.from_status is None
    # assert history.to_status == ApplicationStatus.DRAFT
    # assert history.changed_by == 5
    # assert history.reason
    # A draft writes no history row: the history starts at submission.
    assert len(added_records) == 1
    assert not any(isinstance(r, ApplicationStatusHistory) for r in added_records)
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
    # assert len(added_records) == 2
    assert len(added_records) == 1  # the application only: a draft writes no history row
    db.rollback.assert_called_once_with()
    db.refresh.assert_not_called()


# A draft no longer writes a history row, so this case cannot happen. Kept for reference:
# def test_create_draft_rolls_back_unexpected_history_error():
#     db, added_records = make_db()
#
#     def add_record(record):
#         if isinstance(record, ApplicationStatusHistory):
#             raise RuntimeError("history write failed")
#         added_records.append(record)
#
#     db.add.side_effect = add_record
#
#     with pytest.raises(RuntimeError, match="history write failed"):
#         create_draft(db, user_id=5, standard_version_id=9)
#
#     assert len(added_records) == 1
#     db.rollback.assert_called_once_with()
#     db.commit.assert_not_called()
def test_create_draft_rolls_back_unexpected_error():
    """Same check as above, with an error while writing the application."""
    db, added_records = make_db()
    db.flush.side_effect = RuntimeError("write failed")

    with pytest.raises(RuntimeError, match="write failed"):
        create_draft(db, user_id=5, standard_version_id=9)

    assert len(added_records) == 1
    db.rollback.assert_called_once_with()
    db.commit.assert_not_called()


# Tests of list_applications and get_application, which served only /api/demandes
# (now unplugged; /api/applications has its own tests). Kept for reference:
# def test_list_applications_filters_orders_and_paginates_factory_results():
#     applications = [SimpleNamespace(id=73), SimpleNamespace(id=72)]
#     factory_query = MagicMock()
#     factory_query.filter.return_value.first.return_value = SimpleNamespace(id=12)
#     application_query = MagicMock()
#     (
#         application_query.filter.return_value
#         .order_by.return_value
#         .offset.return_value
#         .limit.return_value
#         .all.return_value
#     ) = applications
#     db = MagicMock()
#     db.query.side_effect = {
#         Factory: factory_query,
#         Application: application_query,
#     }.__getitem__
#
#     result = list_applications(db, user_id=5, skip=20, limit=10)
#
#     assert result == applications
#     factory_filter = factory_query.filter.call_args.args[0]
#     assert factory_filter.left.name == "user_id"
#     assert factory_filter.right.value == 5
#     application_filter = application_query.filter.call_args.args[0]
#     assert application_filter.left.name == "factory_id"
#     assert application_filter.right.value == 12
#     order_by = application_query.filter.return_value.order_by
#     order_by.assert_called_once()
#     assert tuple(map(str, order_by.call_args.args)) == (
#         "application.created_at DESC",
#         "application.id DESC",
#     )
#     application_query.filter.return_value.order_by.return_value.offset.assert_called_once_with(
#         20
#     )
#     application_query.filter.return_value.order_by.return_value.offset.return_value.limit.assert_called_once_with(
#         10
#     )
#
#
# def test_list_applications_rejects_user_without_factory():
#     factory_query = MagicMock()
#     factory_query.filter.return_value.first.return_value = None
#     db = MagicMock()
#     db.query.return_value = factory_query
#
#     with pytest.raises(HTTPException) as exc_info:
#         list_applications(db, user_id=5)
#
#     assert exc_info.value.status_code == 403
#     assert db.query.call_count == 1
#
#
# def test_get_application_returns_one_owned_by_factory():
#     application = SimpleNamespace(id=73, factory_id=12)
#     factory_query = MagicMock()
#     factory_query.filter.return_value.first.return_value = SimpleNamespace(id=12)
#     application_query = MagicMock()
#     application_query.filter.return_value.first.return_value = application
#     db = MagicMock()
#     db.query.side_effect = {
#         Factory: factory_query,
#         Application: application_query,
#     }.__getitem__
#
#     result = get_application(db, user_id=5, application_id=73)
#
#     assert result is application
#     factory_filter = factory_query.filter.call_args.args[0]
#     assert factory_filter.left.name == "user_id"
#     assert factory_filter.right.value == 5
#     application_filters = application_query.filter.call_args.args
#     assert len(application_filters) == 2
#     assert application_filters[0].left.name == "id"
#     assert application_filters[0].right.value == 73
#     assert application_filters[1].left.name == "factory_id"
#     assert application_filters[1].right.value == 12
#
#
# @pytest.mark.parametrize(
#     ("factory", "application"),
#     [
#         (None, None),
#         (SimpleNamespace(id=12), None),
#     ],
# )
# def test_get_application_returns_not_found_when_missing_or_not_owned(
#     factory,
#     application,
# ):
#     factory_query = MagicMock()
#     factory_query.filter.return_value.first.return_value = factory
#     application_query = MagicMock()
#     application_query.filter.return_value.first.return_value = application
#     db = MagicMock()
#     db.query.side_effect = {
#         Factory: factory_query,
#         Application: application_query,
#     }.__getitem__
#
#     with pytest.raises(HTTPException) as exc_info:
#         get_application(db, user_id=5, application_id=73)
#
#     assert exc_info.value.status_code == (
#         403 if factory is None else 404
#     )
