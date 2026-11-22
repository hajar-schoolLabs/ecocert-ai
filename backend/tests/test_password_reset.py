"""Forgot password and reset password, on the ecocert_test PostgreSQL database."""
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import pytest
from jose import jwt

from app.core.config import settings
from app.core.password_reset import create_reset_token
from app.core.security import create_access_token

EMAIL = "reset@example.com"
NEW_PASSWORD = "NewPassword456!"


@pytest.fixture
def outbox(monkeypatch):
    """Catch the emails instead of sending them."""
    sent = []
    monkeypatch.setattr(
        "app.services.auth_service.send_email",
        lambda to, subject, body: sent.append({"to": to, "subject": subject, "body": body}) or True,
    )
    return sent


def token_from(email: dict) -> str:
    link = next(line for line in email["body"].splitlines() if "/reset-password?token=" in line)
    return parse_qs(urlparse(link.strip()).query)["token"][0]


def ask_reset(client, email=EMAIL):
    return client.post("/api/auth/forgot-password", json={"email": email})


def reset(client, token, password=NEW_PASSWORD):
    return client.post("/api/auth/reset-password", json={"token": token, "password": password})


def test_full_reset_flow(client, register_and_login, login, outbox):
    register_and_login(EMAIL)

    response = ask_reset(client)

    assert response.status_code == 202
    assert len(outbox) == 1 and outbox[0]["to"] == EMAIL
    assert settings.FRONTEND_URL in outbox[0]["body"]
    response = reset(client, token_from(outbox[0]))
    assert response.status_code == 200
    assert login(EMAIL, NEW_PASSWORD)  # the new password works
    old = client.post("/api/auth/login", data={"username": EMAIL, "password": "Password123!"})
    assert old.status_code == 401  # the old one does not


def test_email_is_not_case_sensitive(client, register_and_login, outbox):
    register_and_login(EMAIL)

    ask_reset(client, "  Reset@Example.COM ")

    assert len(outbox) == 1


def test_unknown_email_gets_the_same_answer_and_no_email(client, register_and_login, outbox):
    register_and_login(EMAIL)
    known = ask_reset(client)
    outbox.clear()

    unknown = ask_reset(client, "nobody@example.com")

    assert unknown.status_code == known.status_code == 202
    assert unknown.json() == known.json()
    assert outbox == []


def test_inactive_account_gets_no_email(client, register_and_login, db_session, outbox):
    from app.models.user import User
    register_and_login(EMAIL)
    db_session.query(User).filter_by(email=EMAIL).update({"is_active": False})
    db_session.commit()

    assert ask_reset(client).status_code == 202
    assert outbox == []


def test_a_link_works_only_once(client, register_and_login, outbox):
    register_and_login(EMAIL)
    ask_reset(client)
    token = token_from(outbox[0])

    assert reset(client, token).status_code == 200
    second = reset(client, token, "AnotherPassword789!")

    assert second.status_code == 400
    assert "invalid or has expired" in second.json()["detail"]


def test_an_older_link_stops_working_after_a_reset(client, register_and_login, outbox):
    register_and_login(EMAIL)
    ask_reset(client)
    ask_reset(client)
    first, second = token_from(outbox[0]), token_from(outbox[1])

    assert reset(client, second).status_code == 200
    assert reset(client, first, "AnotherPassword789!").status_code == 400


def test_expired_link_is_refused(client, register_and_login, db_session):
    from app.models.user import User
    register_and_login(EMAIL)
    user = db_session.query(User).filter_by(email=EMAIL).one()
    token = create_reset_token(user.id, user.password_hash)
    claims = jwt.get_unverified_claims(token)
    claims["exp"] = int(claims["exp"]) - int(timedelta(hours=1).total_seconds())
    expired = jwt.encode(claims, f"{settings.SECRET_KEY}:password_reset",
                         algorithm=settings.JWT_ALGORITHM)

    assert reset(client, expired).status_code == 400


def test_login_token_cannot_reset_a_password(client, register_and_login, db_session):
    from app.models.user import User
    register_and_login(EMAIL)
    user = db_session.query(User).filter_by(email=EMAIL).one()
    access_token = create_access_token({"sub": str(user.id), "role": "FACTORY"})

    assert reset(client, access_token).status_code == 400


def test_reset_token_cannot_be_used_to_sign_in(client, register_and_login, outbox):
    register_and_login(EMAIL)
    ask_reset(client)
    token = token_from(outbox[0])

    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401


def test_garbage_token_is_refused(client):
    assert reset(client, "not-a-token").status_code == 400


@pytest.mark.parametrize("password", ["short", "x" * 73])
def test_new_password_follows_the_registration_rules(client, password):
    assert reset(client, "any-token", password).status_code == 422
