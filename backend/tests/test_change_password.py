"""Change password (signed-in users) and the admin password rule, on ecocert_test."""
import pytest

from app.core.password_reset import create_reset_token
from app.services.auth_service import admin_password_problem

FACTORY_EMAIL = "change@example.com"
OLD = "Password123!"  # PASSWORD of conftest.py
STRONG_ADMIN = "Str0ng-Admin-Pass!"


def change(client, headers, current, new):
    return client.post("/api/auth/change-password", headers=headers,
                       json={"current_password": current, "new_password": new})


def test_factory_changes_its_password(client, register_and_login, login):
    headers = register_and_login(FACTORY_EMAIL)

    response = change(client, headers, OLD, "NewFactory456!")

    assert response.status_code == 200
    assert login(FACTORY_EMAIL, "NewFactory456!")
    old = client.post("/api/auth/login", data={"username": FACTORY_EMAIL, "password": OLD})
    assert old.status_code == 401


def test_admin_changes_its_password(client, admin, login):
    headers = login(admin.email)

    assert change(client, headers, OLD, STRONG_ADMIN).status_code == 200
    assert login(admin.email, STRONG_ADMIN)


def test_admin_password_must_be_strong(client, admin, login):
    headers = login(admin.email)

    response = change(client, headers, OLD, "onlylowercase")

    assert response.status_code == 422
    assert "at least 12 characters" in response.json()["detail"]
    assert login(admin.email, OLD)  # nothing changed


def test_factory_keeps_the_registration_rule(client, register_and_login):
    headers = register_and_login(FACTORY_EMAIL)

    assert change(client, headers, OLD, "simple12").status_code == 200  # 8 characters is enough


def test_wrong_current_password_is_refused(client, register_and_login, login):
    headers = register_and_login(FACTORY_EMAIL)

    response = change(client, headers, "WrongPassword!", "NewFactory456!")

    assert response.status_code == 400
    assert response.json()["detail"] == "Your current password is incorrect."
    assert login(FACTORY_EMAIL, OLD)


def test_new_password_must_be_different(client, register_and_login):
    headers = register_and_login(FACTORY_EMAIL)

    assert change(client, headers, OLD, OLD).status_code == 400


def test_signed_in_only(client):
    assert change(client, {}, OLD, "NewFactory456!").status_code == 401


def test_old_reset_link_stops_working_after_a_change(client, register_and_login, db_session):
    from app.models.user import User
    headers = register_and_login(FACTORY_EMAIL)
    user = db_session.query(User).filter_by(email=FACTORY_EMAIL).one()
    token = create_reset_token(user.id, user.password_hash)

    change(client, headers, OLD, "NewFactory456!")
    response = client.post("/api/auth/reset-password",
                           json={"token": token, "password": "Another789!"})

    assert response.status_code == 400


def test_admin_reset_link_also_needs_a_strong_password(client, admin):
    token = create_reset_token(admin.id, admin.password_hash)

    weak = client.post("/api/auth/reset-password", json={"token": token, "password": "weakpass1"})
    strong = client.post("/api/auth/reset-password", json={"token": token, "password": STRONG_ADMIN})

    assert weak.status_code == 422
    assert strong.status_code == 200


@pytest.mark.parametrize("password, ok", [
    ("Str0ng-Admin-Pass!", True),
    ("Short1!a", False),            # too short
    ("alllowercase123!", False),    # no upper case
    ("ALLUPPERCASE123!", False),    # no lower case
    ("NoDigitsHere!!", False),      # no digit
    ("NoSymbols12345", False),      # no symbol
])
def test_admin_password_rule(password, ok):
    assert (admin_password_problem(password) is None) is ok
