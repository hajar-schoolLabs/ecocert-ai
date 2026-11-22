# import os  # only used by the old fixture (commented below)
from datetime import date
from uuid import uuid4

import pytest
# from sqlalchemy import create_engine
# from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.agents.input_schemas.agent_2_contract import Agent2Output
from app.agents.output_schemas.agent_3_schema import (
    Agent3VerificationOutput,
    DocumentFinding,
)
# from app.core.database import Base
from app.models import (
    AgentExecution,
    Analysis,
    Application,
    Factory,
    Standard,
    StandardVersion,
    User,
)
from app.models.enums import (
    AgentCode,
    AgentStatus,
    ApplicationStatus,
    StandardStatus,
    UserRole,
)
from app.services import agent_3_service


# Old fixture, kept as comments. It needed AGENT3_TEST_DATABASE_URL, which nobody
# had, so the test was always skipped, and it used create_all instead of Alembic.
# @pytest.fixture(scope="module")
# def postgres_engine():
#     database_url = os.getenv("AGENT3_TEST_DATABASE_URL")
#     if not database_url:
#         pytest.skip("AGENT3_TEST_DATABASE_URL is not configured")
#
#     url = make_url(database_url)
#     if not url.drivername.startswith("postgresql"):
#         pytest.fail("Agent 3 persistence integration requires PostgreSQL")
#     if url.database != "ecocert_agent3_test":
#         pytest.fail(
#             "Refusing to run Agent 3 persistence test outside "
#             "the dedicated ecocert_agent3_test database"
#         )
#
#     engine = create_engine(database_url)
#     Base.metadata.create_all(engine)
#     try:
#         yield engine
#     finally:
#         Base.metadata.drop_all(engine)
#         engine.dispose()
@pytest.fixture
def postgres_engine(test_engine, db_session):
    """ecocert_test (conftest.py): built with the Alembic migrations, emptied after each test."""
    yield test_engine


def test_service_persists_agent_3_output_json_to_postgresql(
    postgres_engine,
    monkeypatch,
):
    with Session(postgres_engine) as db:
        user = User(
            name="Agent 3 Test",
            email=f"agent3-{uuid4()}@example.test",
            password_hash="not-a-real-password",
            role=UserRole.ADMIN,
        )
        db.add(user)
        db.flush()
        factory = Factory(
            user=user,
            name="PostgreSQL Test Factory",
            sector="Cement",
            country="Test",
        )
        standard = Standard(
            name="Agent 3 Test Standard",
            sector="Cement",
            created_by=user.id,
        )
        version = StandardVersion(
            standard=standard,
            version_number=1,
            status=StandardStatus.DRAFT,
        )
        application = Application(
            factory=factory,
            standard_version=version,
            status=ApplicationStatus.DRAFT,
        )
        analysis = Analysis(
            application=application,
            attempt_number=1,
            triggered_by=user.id,
        )
        db.add_all([user, factory, standard, version, application, analysis])
        db.flush()
        db.commit()
        analysis_id = analysis.id

        expected_output = Agent3VerificationOutput(
            documents=[
                DocumentFinding(
                    type="permit",
                    status="needs_review",
                    review_reasons=["Expiry date requires manual review."],
                )
            ],
            inconsistencies=[],
            documentary_status="needs_review",
        )
        monkeypatch.setattr(
            agent_3_service,
            "run_agent_3",
            lambda *args, **kwargs: expected_output,
        )

        result = agent_3_service.execute_agent_3_for_analysis(
            db,
            analysis_id,
            Agent2Output(
                file="report.pdf",
                kind="emission_report",
                schema_version="1.0",
                status="OK",
                factory_id=None,
            ),
            evaluation_date=date(2026, 11, 18),
        )

        stored = (
            db.query(AgentExecution)
            .filter(
                AgentExecution.analysis_id == analysis_id,
                AgentExecution.agent_code == AgentCode.VERIFICATION,
            )
            .one()
        )
        assert result == expected_output
        assert stored.status == AgentStatus.COMPLETED
        assert stored.output_json == expected_output.model_dump(mode="json")
        assert stored.output_json["documentary_status"] == "needs_review"
