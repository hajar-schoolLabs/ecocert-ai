"""Registration, login, the current user and role checks."""
from app.models.enums import UserRole
from app.models.factory import Factory
from app.models.user import User

EMAIL = "sara@example.com"
PASSWORD = "Password123!"


def test_register_creates_user_and_factory(client, db_session, make_account):
    response = client.post("/api/auth/register", json=make_account(EMAIL, "Atlas Works"))

    assert response.status_code == 201
    body = response.json()
    assert body["role"] == "FACTORY"
    assert body["factory"]["name"] == "Atlas Works"
    assert body["factory"]["user_id"] == body["id"]
    assert db_session.query(Factory).count() == 1


def test_register_never_returns_the_password(client, make_account):
    response = client.post("/api/auth/register", json=make_account(EMAIL))

    assert "password" not in response.text


def test_register_stores_a_bcrypt_hash(client, db_session, make_account):
    client.post("/api/auth/register", json=make_account(EMAIL))

    stored = db_session.query(User).one().password_hash
    assert stored.startswith("$2b$")
    assert PASSWORD not in stored


def test_register_cannot_choose_the_role(client, make_account):
    payload = {**make_account(EMAIL), "role": "ADMIN"}

    response = client.post("/api/auth/register", json=payload)

    assert response.json()["role"] == UserRole.FACTORY.value


def test_duplicate_email_is_refused(client, make_account):
    client.post("/api/auth/register", json=make_account(EMAIL))

    response = client.post("/api/auth/register", json=make_account(EMAIL.upper()))

    assert response.status_code == 409


def test_invalid_email_is_refused(client, make_account):
    assert client.post("/api/auth/register", json=make_account("not-an-email")).status_code == 422


def test_short_password_is_refused(client, make_account):
    payload = {**make_account(EMAIL), "password": "short"}

    assert client.post("/api/auth/register", json=payload).status_code == 422


def test_password_over_72_bytes_is_refused_at_register(client, make_account):
    payload = {**make_account(EMAIL), "password": "x" * 73}

    assert client.post("/api/auth/register", json=payload).status_code == 422


def test_password_limit_counts_bytes_not_characters(client, make_account):
    # 37 characters, but 74 bytes in UTF-8.
    payload = {**make_account(EMAIL), "password": "é" * 37}

    assert client.post("/api/auth/register", json=payload).status_code == 422


def test_invalid_factory_creates_nothing(client, db_session, make_account):
    payload = make_account(EMAIL)
    payload["factory"]["country"] = ""

    response = client.post("/api/auth/register", json=payload)

    assert response.status_code == 422
    assert db_session.query(User).count() == 0


def test_login_returns_a_bearer_token(client, make_account):
    client.post("/api/auth/register", json=make_account(EMAIL))

    response = client.post("/api/auth/login", data={"username": EMAIL.upper(), "password": PASSWORD})

    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
    assert response.json()["access_token"]


def test_login_with_wrong_password_fails(client, make_account):
    client.post("/api/auth/register", json=make_account(EMAIL))

    response = client.post("/api/auth/login", data={"username": EMAIL, "password": "wrong-one"})

    assert response.status_code == 401


def test_login_with_password_over_72_bytes_is_refused(client, make_account):
    client.post("/api/auth/register", json=make_account(EMAIL))

    response = client.post("/api/auth/login", data={"username": EMAIL, "password": "x" * 73})

    assert response.status_code == 422


def test_me_returns_the_user_without_the_hash(client, register_and_login):
    response = client.get("/api/auth/me", headers=register_and_login(EMAIL))

    assert response.status_code == 200
    assert response.json()["email"] == EMAIL
    assert "password" not in response.text


def test_me_needs_a_token(client):
    assert client.get("/api/auth/me").status_code == 401


def test_me_refuses_a_bad_token(client):
    response = client.get("/api/auth/me", headers={"Authorization": "Bearer invalid"})

    assert response.status_code == 401


def test_admin_cannot_use_factory_routes(client, admin, login):
    headers = login(admin.email)

    assert client.get("/api/auth/me", headers=headers).status_code == 200
    assert client.get("/api/factories/me", headers=headers).status_code == 403
