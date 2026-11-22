"""Old tests of /api/demandes, kept as comments.

The API was replaced by /api/applications: the same checks are in
tests/test_applications_routes.py."""

# from datetime import datetime, timezone
# from types import SimpleNamespace
#
# import pytest
# from fastapi import HTTPException
# from fastapi.testclient import TestClient
#
# from app.core.database import get_db
# from app.core.dependencies import get_current_user
# from app.main import app
# from app.models.enums import ApplicationStatus, UserRole
# from app.api.routes import demandes as demandes_routes
#
#
# client = TestClient(app)
# fake_factory = SimpleNamespace(id=5, role=UserRole.FACTORY, is_active=True)
# fake_admin = SimpleNamespace(id=1, role=UserRole.ADMIN, is_active=True)
#
#
# def fake_db():
#     yield SimpleNamespace()
#
#
# @pytest.fixture(autouse=True)
# def clear_dependency_overrides():
#     app.dependency_overrides.clear()
#     yield
#     app.dependency_overrides.clear()
#
#
# def test_create_draft_requires_authentication():
#     response = client.post(
#         "/api/demandes/",
#         json={"standard_version_id": 3},
#     )
#
#     assert response.status_code == 401
#
#
# def test_non_factory_cannot_create_draft():
#     app.dependency_overrides[get_db] = fake_db
#     app.dependency_overrides[get_current_user] = lambda: fake_admin
#
#     response = client.post(
#         "/api/demandes/",
#         json={"standard_version_id": 3},
#     )
#
#     assert response.status_code == 403
#
#
# def test_create_draft_returns_application(monkeypatch):
#     app.dependency_overrides[get_db] = fake_db
#     app.dependency_overrides[get_current_user] = lambda: fake_factory
#     application = SimpleNamespace(
#         id=19,
#         factory_id=12,
#         standard_version_id=3,
#         status=ApplicationStatus.DRAFT,
#         created_at=datetime.now(timezone.utc),
#         submitted_at=None,
#     )
#     service_call = {}
#
#     def create_draft(db, user_id, standard_version_id):
#         service_call.update(
#             db=db,
#             user_id=user_id,
#             standard_version_id=standard_version_id,
#         )
#         return application
#
#     monkeypatch.setattr(
#         demandes_routes.application_service,
#         "create_draft",
#         create_draft,
#     )
#
#     response = client.post(
#         "/api/demandes/",
#         json={"standard_version_id": 3},
#     )
#
#     assert response.status_code == 201
#     response_data = response.json()
#     assert response_data["id"] == 19
#     assert response_data["factory_id"] == 12
#     assert response_data["standard_version_id"] == 3
#     assert response_data["status"] == "DRAFT"
#     assert datetime.fromisoformat(
#         response_data["created_at"].replace("Z", "+00:00")
#     ) == application.created_at
#     assert response_data["submitted_at"] is None
#     assert service_call["user_id"] == fake_factory.id
#     assert service_call["standard_version_id"] == 3
#
#
# def test_create_draft_rejects_factory_id_in_request(monkeypatch):
#     app.dependency_overrides[get_db] = fake_db
#     app.dependency_overrides[get_current_user] = lambda: fake_factory
#     monkeypatch.setattr(
#         demandes_routes.application_service,
#         "create_draft",
#         lambda *args: pytest.fail("service should not run for invalid input"),
#     )
#
#     response = client.post(
#         "/api/demandes/",
#         json={"standard_version_id": 3, "factory_id": 99},
#     )
#
#     assert response.status_code == 422
#
#
# def test_list_demandes_requires_authentication():
#     response = client.get("/api/demandes/")
#
#     assert response.status_code == 401
#
#
# def test_non_factory_cannot_list_demandes():
#     app.dependency_overrides[get_db] = fake_db
#     app.dependency_overrides[get_current_user] = lambda: fake_admin
#
#     response = client.get("/api/demandes/")
#
#     assert response.status_code == 403
#
#
# def test_list_demandes_returns_paginated_factory_applications(monkeypatch):
#     app.dependency_overrides[get_db] = fake_db
#     app.dependency_overrides[get_current_user] = lambda: fake_factory
#     created_at = datetime.now(timezone.utc)
#     service_call = {}
#
#     def list_applications(db, user_id, skip, limit):
#         service_call.update(
#             db=db,
#             user_id=user_id,
#             skip=skip,
#             limit=limit,
#         )
#         return [
#             SimpleNamespace(
#                 id=19,
#                 factory_id=12,
#                 standard_version_id=3,
#                 status=ApplicationStatus.DRAFT,
#                 created_at=created_at,
#                 submitted_at=None,
#             )
#         ]
#
#     monkeypatch.setattr(
#         demandes_routes.application_service,
#         "list_applications",
#         list_applications,
#     )
#
#     response = client.get("/api/demandes/?skip=5&limit=10")
#
#     assert response.status_code == 200
#     assert response.json()[0]["id"] == 19
#     assert response.json()[0]["status"] == "DRAFT"
#     assert response.json()[0]["submitted_at"] is None
#     assert service_call["user_id"] == fake_factory.id
#     assert service_call["skip"] == 5
#     assert service_call["limit"] == 10
#
#
# def test_list_demandes_uses_default_pagination(monkeypatch):
#     app.dependency_overrides[get_db] = fake_db
#     app.dependency_overrides[get_current_user] = lambda: fake_factory
#     service_call = {}
#
#     def list_applications(db, user_id, skip, limit):
#         service_call.update(skip=skip, limit=limit)
#         return []
#
#     monkeypatch.setattr(
#         demandes_routes.application_service,
#         "list_applications",
#         list_applications,
#     )
#
#     response = client.get("/api/demandes/")
#
#     assert response.status_code == 200
#     assert response.json() == []
#     assert service_call == {"skip": 0, "limit": 20}
#
#
# @pytest.mark.parametrize(
#     "query",
#     ["skip=-1", "limit=0", "limit=101"],
# )
# def test_list_demandes_rejects_invalid_pagination(query):
#     app.dependency_overrides[get_db] = fake_db
#     app.dependency_overrides[get_current_user] = lambda: fake_factory
#
#     response = client.get(f"/api/demandes/?{query}")
#
#     assert response.status_code == 422
#
#
# def test_get_demande_requires_authentication():
#     response = client.get("/api/demandes/19")
#
#     assert response.status_code == 401
#
#
# def test_non_factory_cannot_get_demande():
#     app.dependency_overrides[get_db] = fake_db
#     app.dependency_overrides[get_current_user] = lambda: fake_admin
#
#     response = client.get("/api/demandes/19")
#
#     assert response.status_code == 403
#
#
# def test_get_demande_returns_owned_application(monkeypatch):
#     app.dependency_overrides[get_db] = fake_db
#     app.dependency_overrides[get_current_user] = lambda: fake_factory
#     application = SimpleNamespace(
#         id=19,
#         factory_id=12,
#         standard_version_id=3,
#         status=ApplicationStatus.DRAFT,
#         created_at=datetime.now(timezone.utc),
#         submitted_at=None,
#     )
#     service_call = {}
#
#     def get_application(db, user_id, application_id):
#         service_call.update(
#             user_id=user_id,
#             application_id=application_id,
#         )
#         return application
#
#     monkeypatch.setattr(
#         demandes_routes.application_service,
#         "get_application",
#         get_application,
#     )
#
#     response = client.get("/api/demandes/19")
#
#     assert response.status_code == 200
#     assert response.json()["id"] == 19
#     assert response.json()["factory_id"] == 12
#     assert response.json()["status"] == "DRAFT"
#     assert response.json()["submitted_at"] is None
#     assert service_call == {"user_id": fake_factory.id, "application_id": 19}
#
#
# def test_get_demande_returns_404_for_missing_or_other_factory(monkeypatch):
#     app.dependency_overrides[get_db] = fake_db
#     app.dependency_overrides[get_current_user] = lambda: fake_factory
#
#     def get_application(db, user_id, application_id):
#         raise HTTPException(status_code=404, detail="Application not found")
#
#     monkeypatch.setattr(
#         demandes_routes.application_service,
#         "get_application",
#         get_application,
#     )
#
#     response = client.get("/api/demandes/999")
#
#     assert response.status_code == 404
