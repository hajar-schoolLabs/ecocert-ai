"""Service layer: links Agent 4 (scoring) to the database.

Reads, for one analysis:
- the limits of the standard: StandardVersion.extracted_criteria (Agent 1) and scoring_rules
- the outputs of Agent 2 and Agent 3: agent_execution.output_json (EMISSION, VERIFICATION)

Writes:
- one agent_execution row with agent_code SCORING (status, output, times, error)
- analysis.global_score and analysis.recommendation
- one criterion_result row per scored pollutant, when the standard version has
  criterion rows with the same code (NOx, SO2, ...)

It never changes the status of the analysis or of the application:
that is the job of the orchestrator.
"""
from datetime import datetime, timezone

from loguru import logger
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.agents.agent_4_scoring import run_agent_4
from app.agents.output_schemas.agent_4_schema import ScoringResult
from app.models.agent_execution import AgentExecution
from app.models.analysis import Analysis
from app.models.criterion_result import CriterionResult
from app.models.enums import AgentCode, AgentStatus, AnalysisStatus, ComplianceStatus, Recommendation

MODEL_NAME = "deterministic-python"
RULES_VERSION = "agent-4-v1"


class Agent4Error(Exception):
    """Agent 4 could not score the analysis. The reason is saved in agent_execution."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _execution(db: Session, analysis_id: int, code: AgentCode):
    return (
        db.query(AgentExecution)
        .filter(AgentExecution.analysis_id == analysis_id, AgentExecution.agent_code == code)
        .first()
    )


def _completed_output(db: Session, analysis_id: int, code: AgentCode) -> dict:
    execution = _execution(db, analysis_id, code)
    if execution is None or execution.status != AgentStatus.COMPLETED:
        raise Agent4Error(f"{code.value} agent has not completed for analysis {analysis_id}")
    if not execution.output_json:
        raise Agent4Error(f"{code.value} agent has no output for analysis {analysis_id}")
    return execution.output_json


def _save_criterion_results(db: Session, analysis: Analysis, result: ScoringResult) -> int:
    """Write one criterion_result per pollutant that has a matching criterion row."""
    criteria = {criterion.code: criterion
                for criterion in analysis.application.standard_version.criteria}
    saved = 0
    for score in result.criteria_results:
        criterion = criteria.get(score.code)
        if criterion is None:
            continue
        row = (
            db.query(CriterionResult)
            .filter(CriterionResult.analysis_id == analysis.id,
                    CriterionResult.criterion_id == criterion.id)
            .first()
        )
        if row is None:
            row = CriterionResult(analysis_id=analysis.id, criterion_id=criterion.id)
            db.add(row)
        row.declared_value = score.declared_value
        row.sensor_value = score.sensor_value
        row.retained_value = score.retained_value
        row.compliance_status = ComplianceStatus(score.compliance_status)
        row.obtained_score = 100 if score.compliance_status == "COMPLIANT" else 0
        row.score_contribution = score.points
        row.justification = score.justification
        row.evidence = {"limit": score.limit, "unit": score.unit, "operator": "<="}
        saved += 1

    if saved < len(result.criteria_results):
        logger.warning(
            f"Analysis {analysis.id}: {len(result.criteria_results) - saved} scored pollutant(s) "
            "have no criterion row, so no criterion_result was written for them"
        )
    return saved


def _mark_error(db: Session, execution: AgentExecution, analysis_id: int, message: str) -> None:
    """Undo the unsaved changes and set the SCORING row to ERROR with the reason."""
    db.rollback()
    execution.status = AgentStatus.ERROR
    execution.output_json = None
    execution.error_message = message
    execution.finished_at = _now()
    db.commit()
    logger.error(f"Agent 4 failed for analysis {analysis_id}: {message}")


def execute_agent_4(db: Session, analysis_id: int) -> ScoringResult:
    """
    Run Agent 4 on one analysis and save the result.

    Called by the orchestrator once Agent 2 (EMISSION) and Agent 3 (VERIFICATION)
    are COMPLETED. Running it again on the same analysis replaces the previous result.

    Raises:
        ValueError: the analysis does not exist
        Agent4Error: the analysis cannot be scored (missing inputs, invalid output,
                     unexpected error, result not saved, analysis already completed).
                     The SCORING row is set to ERROR with the reason, except when
                     the analysis is already completed.
    """
    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        raise ValueError(f"Analysis {analysis_id} not found")
    if analysis.status == AnalysisStatus.COMPLETED:
        raise Agent4Error(f"Analysis {analysis_id} is already completed")

    execution = _execution(db, analysis_id, AgentCode.SCORING)
    if execution is None:
        execution = AgentExecution(analysis_id=analysis_id, agent_code=AgentCode.SCORING)
        db.add(execution)
    execution.status = AgentStatus.PROCESSING
    execution.model = MODEL_NAME
    execution.prompt_version = RULES_VERSION
    execution.started_at = _now()
    execution.finished_at = None
    execution.error_message = None
    execution.output_json = None
    db.commit()

    version = analysis.application.standard_version
    try:
        if not version.extracted_criteria:
            raise Agent4Error(f"Standard version {version.id} has no extracted criteria (Agent 1)")
        emissions = _completed_output(db, analysis_id, AgentCode.EMISSION)
        verification = _completed_output(db, analysis_id, AgentCode.VERIFICATION)
        result = run_agent_4(version.extracted_criteria, emissions, verification,
                             version.scoring_rules)
    except (Agent4Error, ValidationError) as error:
        # db.rollback()
        # execution.status = AgentStatus.ERROR
        # execution.error_message = str(error)
        # execution.finished_at = _now()
        # db.commit()
        # logger.error(f"Agent 4 failed for analysis {analysis_id}: {error}")
        _mark_error(db, execution, analysis_id, str(error))
        if isinstance(error, Agent4Error):
            raise
        raise Agent4Error(f"Invalid input for Agent 4: {error}") from error
    except Exception as error:
        # Any other error (a bug, a bad value...) must not leave the row in PROCESSING
        _mark_error(db, execution, analysis_id, f"Unexpected error: {error!r}")
        raise Agent4Error(f"Agent 4 failed unexpectedly: {error!r}") from error

    # execution.status = AgentStatus.COMPLETED
    # execution.output_json = result.model_dump(mode="json")
    # execution.finished_at = _now()
    # analysis.global_score = result.overall_score
    # analysis.recommendation = Recommendation(result.recommendation)
    # saved = _save_criterion_results(db, analysis, result)
    # db.commit()
    try:
        execution.status = AgentStatus.COMPLETED
        execution.output_json = result.model_dump(mode="json")
        execution.finished_at = _now()
        analysis.global_score = result.overall_score
        analysis.recommendation = Recommendation(result.recommendation)
        saved = _save_criterion_results(db, analysis, result)
        db.commit()
    except Exception as error:
        # Saving failed (database error...): nothing of the result is kept,
        # and the SCORING row says why instead of staying in PROCESSING
        _mark_error(db, execution, analysis_id, f"Could not save the result: {error!r}")
        raise Agent4Error(f"Agent 4 could not save the result: {error!r}") from error

    logger.info(
        f"Agent 4 scored analysis {analysis_id}: {result.overall_score} "
        f"({result.decision}), {saved} criterion result(s) saved"
    )
    return result
