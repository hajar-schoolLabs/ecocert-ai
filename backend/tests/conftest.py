"""Fixtures for the auth and factory profile tests, on a real PostgreSQL database.

The models use JSONB and partial indexes, so SQLite cannot be used. A separate
database called ecocert_test is created, and the development data is never touched.
Fixtures are opt-in, so tests that fake the database do not need PostgreSQL.
"""
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.database import Base, get_db
from app.core.security import hash_password
from app.main import app
from app.models.enums import UserRole
from app.models.user import User

TEST_DATABASE = "ecocert_test"
BACKEND_DIR = Path(__file__).resolve().parents[1]
PASSWORD = "Password123!"


def recreate_test_database(admin_url) -> None:
    engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with engine.connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {TEST_DATABASE} WITH (FORCE)"))
        connection.execute(text(f"CREATE DATABASE {TEST_DATABASE}"))
    engine.dispose()


@pytest.fixture(scope="session")
def test_engine():
    """Build ecocert_test with the real migrations, not with create_all."""
    dev_url = make_url(settings.DATABASE_URL)
    test_url = dev_url.set(database=TEST_DATABASE)
    recreate_test_database(dev_url.set(database="postgres"))

    original_url = settings.DATABASE_URL
    settings.DATABASE_URL = test_url.render_as_string(hide_password=False)
    alembic_config = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    command.upgrade(alembic_config, "head")

    engine = create_engine(settings.DATABASE_URL)
    yield engine
    engine.dispose()
    settings.DATABASE_URL = original_url


@pytest.fixture
def db_session(test_engine):
    session = sessionmaker(bind=test_engine, autoflush=False)()
    yield session
    session.rollback()
    session.close()
    tables = ", ".join(f'"{table.name}"' for table in Base.metadata.sorted_tables)
    with test_engine.begin() as connection:
        connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture
def client(test_engine, db_session):
    """API client that uses the test database."""
    factory = sessionmaker(bind=test_engine, autoflush=False)

    def override_get_db():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def make_account():
    """Return a function that builds a valid registration payload."""
    def build(email: str, factory_name: str = "Test Factory") -> dict:
        return {
            "name": "Test User",
            "email": email,
            "password": PASSWORD,
            "factory": {"name": factory_name, "sector": "Cement", "country": "Morocco"},
        }
    return build


@pytest.fixture
def login(client):
    """Return a function that signs in and gives the auth headers."""
    def sign_in(email: str, password: str = PASSWORD) -> dict:
        response = client.post("/api/auth/login", data={"username": email, "password": password})
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}
    return sign_in


@pytest.fixture
def register_and_login(client, make_account, login):
    """Return a function that creates a factory account and gives its auth headers."""
    def create(email: str) -> dict:
        response = client.post("/api/auth/register", json=make_account(email))
        assert response.status_code == 201, response.text
        return login(email)
    return create


@pytest.fixture
def admin(db_session) -> User:
    user = User(
        name="Admin",
        email="admin@example.com",
        password_hash=hash_password(PASSWORD),
        role=UserRole.ADMIN,
    )
    db_session.add(user)
    db_session.commit()
    return user
