"""Tests for the Agent 4 service, on the ecocert_test PostgreSQL database.

The Agent 2 and Agent 3 outputs are written by hand in agent_execution, in their
real formats (EmissionReport and Agent3VerificationOutput), so the tests need
no PDF and no LLM.
"""
from datetime import datetime, timezone

import pytest

from app.core.security import hash_password
from app.models.agent_execution import AgentExecution
from app.models.analysis import Analysis
from app.models.application import Application
from app.models.criterion import Criterion
from app.models.criterion_result import CriterionResult
from app.models.enums import (
    AgentCode, AgentStatus, AnalysisStatus, ApplicationStatus, ComplianceStatus,
    Recommendation, StandardStatus, UserRole,
)
from app.models.factory import Factory
from app.models.standard import Standard
from app.models.standard_version import StandardVersion
from app.models.user import User
from app.services.agent_4_service import Agent4Error, execute_agent_4

CRITERIA = {
    "standard_name": "EHS Guidelines Cement and Lime Manufacturing",
    "sector": "cement",
    "pollutants": {"NOx": 600.0, "SO2": 400.0, "PM": 100.0},
    "permit_required": True,
    "inspection_required": True,
    "additional_pollutants": {"HCl": 10.0, "HF": None, "TOC": None},
    "additional_requirements": [],
}

EMISSIONS = {"file": "emission_report.pdf", "kind": "emission_report", "status": "OK",
             "factory_id": 1, "emissions": [
                 {"pollutant": "NOx", "value": 350, "unit": "mg/Nm3"},
                 {"pollutant": "SO2", "value": 120, "unit": "mg/Nm3"},
                 {"pollutant": "PM", "value": 40, "unit": "mg/Nm3"},
                 {"pollutant": "HCl", "value": 5, "unit": "mg/Nm3", "category": "additional"},
             ]}

VERIFICATION = {
    "documents": [
        {"type": "permit", "status": "not_expired_on_evaluation_date",
         "expiry_date": "2027-12-31"},
        {"type": "inspection_report", "status": "facts_extracted", "violations": []},
        {"type": "sensors", "status": "data_available", "sensor_coverage": [
            {"pollutant": "NOx", "mean_value": 420, "unit": "mg/Nm3", "coverage_complete": True},
        ]},
    ],
    "inconsistencies": [],
    "documentary_status": "documents_checked",
}


@pytest.fixture
def analysis(db_session, admin) -> Analysis:
    """A factory request under analysis, with a published cement standard."""
    owner = User(name="Factory", email="factory@example.com",
                 password_hash=hash_password("Password123!"), role=UserRole.FACTORY)
    db_session.add(owner)
    db_session.flush()
    factory = Factory(user_id=owner.id, name="Atlas Cement", sector="Cement", country="Morocco")
    standard = Standard(name="Cement standard", sector="Cement", created_by=admin.id)
    db_session.add_all([factory, standard])
    db_session.flush()
    version = StandardVersion(standard_id=standard.id, version_number=1,
                              status=StandardStatus.PUBLISHED, extracted_criteria=CRITERIA,
                              validated_by=admin.id, published_at=datetime.now(timezone.utc))
    db_session.add(version)
    db_session.flush()
    application = Application(factory_id=factory.id, standard_version_id=version.id,
                              status=ApplicationStatus.PROCESSING,
                              submitted_at=datetime.now(timezone.utc))
    db_session.add(application)
    db_session.flush()
    row = Analysis(application_id=application.id, attempt_number=1, triggered_by=admin.id,
                   status=AnalysisStatus.PROCESSING)
    db_session.add(row)
    db_session.commit()
    return row


def add_output(db, analysis, code, output, status=AgentStatus.COMPLETED):
    db.add(AgentExecution(analysis_id=analysis.id, agent_code=code, status=status,
                          output_json=output))
    db.commit()


def add_criteria(db, analysis, codes):
    version_id = analysis.application.standard_version_id
    limits = {**CRITERIA["pollutants"], **CRITERIA["additional_pollutants"]}
    for code in codes:
        db.add(Criterion(standard_version_id=version_id, code=code, label=code, operator="<=",
                         threshold_value=limits[code], unit="mg/Nm3",
                         comparison_basis="Annual average", weight=10, is_blocking=True))
    db.commit()


def scoring_row(db, analysis):
    return (db.query(AgentExecution)
            .filter_by(analysis_id=analysis.id, agent_code=AgentCode.SCORING).one())


def test_scores_the_analysis_and_saves_the_result(db_session, analysis):
    add_output(db_session, analysis, AgentCode.EMISSION, EMISSIONS)
    add_output(db_session, analysis, AgentCode.VERIFICATION, VERIFICATION)

    result = execute_agent_4(db_session, analysis.id)

    db_session.refresh(analysis)
    assert result.overall_score == 100
    assert float(analysis.global_score) == 100
    assert analysis.recommendation == Recommendation.FAVORABLE
    execution = scoring_row(db_session, analysis)
    assert execution.status == AgentStatus.COMPLETED
    assert execution.output_json["decision"] == "Certified"
    assert execution.started_at and execution.finished_at
    assert execution.model == "deterministic-python"


def test_does_not_change_analysis_or_application_status(db_session, analysis):
    add_output(db_session, analysis, AgentCode.EMISSION, EMISSIONS)
    add_output(db_session, analysis, AgentCode.VERIFICATION, VERIFICATION)

    execute_agent_4(db_session, analysis.id)

    db_session.refresh(analysis)
    assert analysis.status == AnalysisStatus.PROCESSING
    assert analysis.application.status == ApplicationStatus.PROCESSING


def test_writes_criterion_results_for_existing_criteria(db_session, analysis):
    add_criteria(db_session, analysis, ["NOx", "SO2", "PM"])
    add_output(db_session, analysis, AgentCode.EMISSION, EMISSIONS)
    add_output(db_session, analysis, AgentCode.VERIFICATION, VERIFICATION)

    execute_agent_4(db_session, analysis.id)

    rows = db_session.query(CriterionResult).filter_by(analysis_id=analysis.id).all()
    assert len(rows) == 3  # HCl has no criterion row, so nothing is written for it
    nox = next(r for r in rows if r.criterion.code == "NOx")
    assert float(nox.declared_value) == 350
    assert float(nox.sensor_value) == 420
    assert float(nox.retained_value) == 420
    assert nox.compliance_status == ComplianceStatus.COMPLIANT
    assert nox.justification == "NOx measured 420 <= 600 mg/Nm3."


def test_without_criterion_rows_still_scores(db_session, analysis):
    add_output(db_session, analysis, AgentCode.EMISSION, EMISSIONS)
    add_output(db_session, analysis, AgentCode.VERIFICATION, VERIFICATION)

    execute_agent_4(db_session, analysis.id)

    assert db_session.query(CriterionResult).count() == 0
    assert scoring_row(db_session, analysis).status == AgentStatus.COMPLETED


def test_running_again_replaces_the_result(db_session, analysis):
    add_criteria(db_session, analysis, ["NOx"])
    add_output(db_session, analysis, AgentCode.EMISSION, EMISSIONS)
    add_output(db_session, analysis, AgentCode.VERIFICATION, VERIFICATION)
    execute_agent_4(db_session, analysis.id)

    emission = (db_session.query(AgentExecution)
                .filter_by(analysis_id=analysis.id, agent_code=AgentCode.EMISSION).one())
    emission.output_json = {**EMISSIONS, "emissions": [
        *EMISSIONS["emissions"][1:], {"pollutant": "NOx", "value": 700, "unit": "mg/Nm3"}]}
    db_session.commit()
    result = execute_agent_4(db_session, analysis.id)

    db_session.refresh(analysis)
    assert result.decision == "Rejected"
    assert analysis.recommendation == Recommendation.UNFAVORABLE
    assert db_session.query(AgentExecution).filter_by(agent_code=AgentCode.SCORING).count() == 1
    nox = db_session.query(CriterionResult).one()
    assert nox.compliance_status == ComplianceStatus.NON_COMPLIANT


def test_agent_2_not_completed_is_an_error(db_session, analysis):
    add_output(db_session, analysis, AgentCode.EMISSION, None, status=AgentStatus.PROCESSING)
    add_output(db_session, analysis, AgentCode.VERIFICATION, VERIFICATION)

    with pytest.raises(Agent4Error, match="EMISSION agent has not completed"):
        execute_agent_4(db_session, analysis.id)

    execution = scoring_row(db_session, analysis)
    assert execution.status == AgentStatus.ERROR
    assert "EMISSION" in execution.error_message
    db_session.refresh(analysis)
    assert analysis.global_score is None


def test_missing_agent_3_is_an_error(db_session, analysis):
    add_output(db_session, analysis, AgentCode.EMISSION, EMISSIONS)

    with pytest.raises(Agent4Error, match="VERIFICATION"):
        execute_agent_4(db_session, analysis.id)

    assert scoring_row(db_session, analysis).status == AgentStatus.ERROR


def test_invalid_agent_3_output_is_an_error(db_session, analysis):
    add_output(db_session, analysis, AgentCode.EMISSION, EMISSIONS)
    add_output(db_session, analysis, AgentCode.VERIFICATION,
               {**VERIFICATION, "sensor_values": {"NOx": 420}})  # field not in Agent 3 schema

    with pytest.raises(Agent4Error, match="Invalid input"):
        execute_agent_4(db_session, analysis.id)

    assert scoring_row(db_session, analysis).status == AgentStatus.ERROR


def test_unexpected_scoring_error_sets_the_row_to_error(db_session, analysis, monkeypatch):
    add_output(db_session, analysis, AgentCode.EMISSION, EMISSIONS)
    add_output(db_session, analysis, AgentCode.VERIFICATION, VERIFICATION)

    def crash(*args, **kwargs):
        raise RuntimeError("bug in the scoring")
    monkeypatch.setattr("app.services.agent_4_service.run_agent_4", crash)

    with pytest.raises(Agent4Error, match="failed unexpectedly"):
        execute_agent_4(db_session, analysis.id)

    execution = scoring_row(db_session, analysis)
    assert execution.status == AgentStatus.ERROR  # not left in PROCESSING
    assert "bug in the scoring" in execution.error_message
    assert execution.finished_at is not None


def test_save_error_keeps_nothing_and_sets_the_row_to_error(db_session, analysis, monkeypatch):
    add_output(db_session, analysis, AgentCode.EMISSION, EMISSIONS)
    add_output(db_session, analysis, AgentCode.VERIFICATION, VERIFICATION)

    def fail(*args, **kwargs):
        raise RuntimeError("database is down")
    monkeypatch.setattr("app.services.agent_4_service._save_criterion_results", fail)

    with pytest.raises(Agent4Error, match="could not save"):
        execute_agent_4(db_session, analysis.id)

    execution = scoring_row(db_session, analysis)
    assert execution.status == AgentStatus.ERROR
    assert execution.output_json is None
    db_session.refresh(analysis)
    assert analysis.global_score is None
    assert analysis.recommendation is None


def test_standard_without_extracted_criteria_is_an_error(db_session, analysis):
    analysis.application.standard_version.extracted_criteria = None
    db_session.commit()
    add_output(db_session, analysis, AgentCode.EMISSION, EMISSIONS)
    add_output(db_session, analysis, AgentCode.VERIFICATION, VERIFICATION)

    with pytest.raises(Agent4Error, match="no extracted criteria"):
        execute_agent_4(db_session, analysis.id)


def test_completed_analysis_is_refused(db_session, analysis):
    analysis.status = AnalysisStatus.COMPLETED
    db_session.commit()

    with pytest.raises(Agent4Error, match="already completed"):
        execute_agent_4(db_session, analysis.id)


def test_unknown_analysis_is_refused(db_session):
    with pytest.raises(ValueError, match="not found"):
        execute_agent_4(db_session, 999)
