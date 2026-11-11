import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from urllib.parse import urlparse

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

import app.models
from app.api.routes import demandes as demandes_routes
from app.core.database import Base, get_db
from app.core.dependencies import get_current_user
from app.core.security import create_access_token
from app.main import app
from app.models.application import Application
from app.models.application_status_history import ApplicationStatusHistory
from app.models.document import Document
from app.models.enums import (
    ApplicationStatus,
    DocumentType,
    StandardStatus,
    UserRole,
)
from app.models.factory import Factory
from app.models.required_document import RequiredDocument
from app.models.standard import Standard
from app.models.standard_version import StandardVersion
from app.models.user import User
from app.services.application_service import create_draft


@pytest.fixture(scope="module")
def test_session_factory():
    database_url = os.getenv("TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("TEST_DATABASE_URL is required for isolated PostgreSQL tests")

    parsed_url = urlparse(database_url)
    if (
        not parsed_url.hostname
        or not parsed_url.hostname.startswith("ecocert-draft-test-pg-")
        or parsed_url.path != "/draft_test"
        or parsed_url.username != "draft_test"
    ):
        pytest.fail("Refusing to run integration tests against a non-isolated database")

    engine = create_engine(database_url)
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, expire_on_commit=False)
    engine.dispose()


@pytest.fixture(autouse=True)
def clear_dependency_overrides():
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()


def test_draft_creation_and_concurrent_duplicate_on_isolated_postgres(
    test_session_factory,
):
    with test_session_factory() as db:
        active_user = User(
            name="Active Factory",
            email="active@example.test",
            password_hash="not-used",
            role=UserRole.FACTORY,
            is_active=True,
        )
        inactive_user = User(
            name="Inactive Factory",
            email="inactive@example.test",
            password_hash="not-used",
            role=UserRole.FACTORY,
            is_active=False,
        )
        standard = Standard(
            name="Integration Standard",
            description="PostgreSQL draft test",
            sector="cement",
            created_by=1,
        )
        db.add_all([active_user, inactive_user])
        db.flush()
        standard.created_by = active_user.id
        db.add(standard)
        db.flush()

        active_factory = Factory(
            user_id=active_user.id,
            name="Active Factory Ltd",
            sector="cement",
            country="FR",
        )
        inactive_factory = Factory(
            user_id=inactive_user.id,
            name="Inactive Factory Ltd",
            sector="cement",
            country="FR",
        )
        first_version = StandardVersion(
            standard_id=standard.id,
            version_number=1,
            status=StandardStatus.PUBLISHED,
        )
        concurrent_version = StandardVersion(
            standard_id=standard.id,
            version_number=2,
            status=StandardStatus.PUBLISHED,
        )
        db.add_all(
            [
                active_factory,
                inactive_factory,
                first_version,
                concurrent_version,
            ]
        )
        db.flush()
        db.add(
            RequiredDocument(
                standard_version_id=first_version.id,
                document_type=DocumentType.EMISSION,
                is_required=True,
            )
        )
        active_user_id = active_user.id
        inactive_user_id = inactive_user.id
        active_factory_id = active_factory.id
        first_version_id = first_version.id
        concurrent_version_id = concurrent_version.id
        db.commit()

    def override_get_db():
        with test_session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    response = client.post(
        "/api/demandes/",
        headers={
            "Authorization": (
                "Bearer "
                + create_access_token({"sub": str(active_user_id)})
            )
        },
        json={"standard_version_id": first_version_id},
    )
    assert response.status_code == 201
    response_data = response.json()
    assert response_data["factory_id"] == active_factory_id
    assert response_data["standard_version_id"] == first_version_id
    assert response_data["status"] == ApplicationStatus.DRAFT.value
    assert response_data["submitted_at"] is None

    with test_session_factory() as db:
        saved_application = db.get(Application, response_data["id"])
        assert saved_application is not None
        assert saved_application.factory_id == active_factory_id
        assert saved_application.status == ApplicationStatus.DRAFT
        assert saved_application.submitted_at is None

        history = (
            db.query(ApplicationStatusHistory)
            .filter(
                ApplicationStatusHistory.application_id == saved_application.id
            )
            .one()
        )
        assert history.from_status is None
        assert history.to_status == ApplicationStatus.DRAFT
        assert history.changed_by == active_user_id
        assert history.reason

        required_document = (
            db.query(RequiredDocument)
            .filter(
                RequiredDocument.standard_version_id == first_version_id,
                RequiredDocument.is_required.is_(True),
            )
            .one()
        )
        assert required_document is not None
        assert (
            db.query(Document)
            .filter(Document.application_id == saved_application.id)
            .count()
            == 0
        )

    inactive_response = client.post(
        "/api/demandes/",
        headers={
            "Authorization": (
                "Bearer "
                + create_access_token({"sub": str(inactive_user_id)})
            )
        },
        json={"standard_version_id": first_version_id},
    )
    assert inactive_response.status_code == 401

    barrier = Barrier(2)

    def wait_for_both_duplicate_checks(
        connection,
        cursor,
        statement,
        parameters,
        context,
        executemany,
    ):
        normalized_statement = " ".join(statement.lower().split())
        where_clause = normalized_statement.partition(" where ")[2]
        if (
            normalized_statement.startswith("select")
            and "from application" in normalized_statement
            and "factory_id" in where_clause
            and "standard_version_id" in where_clause
        ):
            barrier.wait(timeout=15)

    event.listen(
        test_session_factory.kw["bind"],
        "before_cursor_execute",
        wait_for_both_duplicate_checks,
    )

    def create_concurrently():
        db = test_session_factory()
        try:
            return create_draft(
                db,
                active_user_id,
                concurrent_version_id,
            )
        finally:
            db.close()

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(create_concurrently)
                for _ in range(2)
            ]
            results = []
            for future in futures:
                try:
                    results.append(future.result(timeout=30))
                except HTTPException as exc:
                    results.append(exc)
    finally:
        event.remove(
            test_session_factory.kw["bind"],
            "before_cursor_execute",
            wait_for_both_duplicate_checks,
        )

    assert sum(isinstance(result, Application) for result in results) == 1
    conflicts = [
        result
        for result in results
        if isinstance(result, HTTPException)
    ]
    assert len(conflicts) == 1
    assert conflicts[0].status_code == 409

    with test_session_factory() as db:
        concurrent_applications = (
            db.query(Application)
            .filter(
                Application.factory_id == active_factory_id,
                Application.standard_version_id == concurrent_version_id,
            )
            .all()
        )
        assert len(concurrent_applications) == 1
        assert (
            db.query(ApplicationStatusHistory)
            .filter(
                ApplicationStatusHistory.application_id
                == concurrent_applications[0].id
            )
            .count()
            == 1
        )
