"""Admin dashboard statistics (GET /api/admin/stats)."""
from datetime import datetime, timedelta, timezone

import pytest

from app.models.analysis import Analysis
from app.models.application import Application
from app.models.decision import Decision
from app.models.enums import (
    AnalysisStatus, ApplicationStatus as AS, DecisionStatus, StandardStatus, UserRole,
)
from app.models.factory import Factory
from app.models.standard import Standard
from app.models.standard_version import StandardVersion
from app.models.user import User

URL = "/api/admin/stats"


@pytest.fixture
def data(db_session, admin):
    standard = Standard(name="EHS Cement", sector="Cement", created_by=admin.id)
    db_session.add(standard)
    db_session.flush()
    version = StandardVersion(standard_id=standard.id, version_number=1, status=StandardStatus.PUBLISHED,
                              extracted_criteria={"pollutants": {}}, validated_by=admin.id,
                              published_at=datetime.now(timezone.utc))
    db_session.add(version)
    db_session.flush()
    now = datetime.now(timezone.utc)
    plan = [  # status, score of the completed analysis, decision
        (AS.CERTIFIED, 88.0, DecisionStatus.GRANTED),
        (AS.ANALYSIS_COMPLETED, 65.0, None),
        (AS.REJECTED, 40.0, DecisionStatus.REJECTED),
        (AS.PENDING, None, None),
        (AS.DRAFT, None, None),  # never counted
    ]
    for index, (status, score, decision) in enumerate(plan):
        owner = User(name=f"F{index}", email=f"f{index}@example.com", password_hash="x", role=UserRole.FACTORY)
        db_session.add(owner)
        db_session.flush()
        factory = Factory(user_id=owner.id, name=f"Factory {index}", sector="Cement", country="Morocco")
        db_session.add(factory)
        db_session.flush()
        row = Application(factory_id=factory.id, standard_version_id=version.id, status=status,
                          submitted_at=None if status == AS.DRAFT else now)
        db_session.add(row)
        db_session.flush()
        if score is not None:
            analysis = Analysis(application_id=row.id, attempt_number=1, triggered_by=admin.id,
                                status=AnalysisStatus.COMPLETED, global_score=score,
                                started_at=now - timedelta(minutes=10), finished_at=now)
            db_session.add(analysis)
            db_session.flush()
            if decision:
                db_session.add(Decision(application_id=row.id, analysis_id=analysis.id, decided_by=admin.id,
                                        decision=decision, justification="Because of the score."))
    db_session.commit()


def test_the_counters_and_scores(client, login, admin, data):
    stats = client.get(URL, headers=login(admin.email)).json()

    counters = stats["counters"]
    assert counters["requests"] == 4  # the draft is not counted
    assert (counters["waiting"], counters["to_decide"], counters["certified"]) == (1, 1, 1)
    assert counters["published_standards"] == 1
    assert stats["scores"]["ranges"] == {"certified": 1, "conditional": 1, "rejected": 1}
    assert stats["scores"]["average"] == 64.33 and stats["scores"]["best"] == 88.0
    assert stats["certification_rate"] == 50.0  # 1 granted out of 2 final decisions
    assert stats["average_analysis_minutes"] == 10.0
    assert "DRAFT" not in stats["by_status"]


def test_the_months_and_the_lists(client, login, admin, data):
    stats = client.get(URL, headers=login(admin.email)).json()

    assert len(stats["per_month"]) == 6
    assert stats["per_month"][-1]["submitted"] == 4
    assert [r["factory"] for r in stats["waiting_requests"]] == ["Factory 3"]


def test_an_empty_database_gives_zeros(client, login, admin):
    stats = client.get(URL, headers=login(admin.email)).json()
    assert stats["counters"]["requests"] == 0
    assert stats["scores"]["average"] is None and stats["certification_rate"] is None


def test_only_an_admin_reads_the_statistics(client, register_and_login):
    assert client.get(URL).status_code == 401
    assert client.get(URL, headers=register_and_login("factory@example.com")).status_code == 403
