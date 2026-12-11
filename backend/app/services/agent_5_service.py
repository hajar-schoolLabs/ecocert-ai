"""Service layer: wires Agent 5 to DB and stores the generated report."""
import json
from datetime import datetime, timezone

from loguru import logger
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.analysis import Analysis
from app.models.agent_execution import AgentExecution
from app.models.enums import AgentCode, AgentStatus
from app.agents.agent_5_report import run_agent_5


async def execute_agent_5_for_analysis(
    db: Session,
    analysis_id: int,
    agent_1_output: dict,
    agent_2_output: dict,
    agent_3_output: dict,
    agent_4_output: dict,
) -> dict:
    """
    Run Agent 5 on an analysis and store the report.

    Args:
        db: Database session
        analysis_id: ID of the analysis to update
        agent_1_output: Criteria (from cache)
        agent_2_output: Emissions (from analysis.agent_2_output)
        agent_3_output: Verification (from analysis.agent_3_output)
        agent_4_output: Score (from Agent 4 in-memory)

    Returns:
        dict: The report in DB format
    """
    # 1. Find the analysis
    analysis = db.query(Analysis).filter(Analysis.id == analysis_id).first()
    if not analysis:
        raise ValueError(f"Analysis {analysis_id} not found")

    execution = (
        db.query(AgentExecution)
        .filter(
            AgentExecution.analysis_id == analysis_id,
            AgentExecution.agent_code == AgentCode.REPORT,
        )
        .first()
    )
    if execution is None:
        execution = AgentExecution(
            analysis_id=analysis_id,
            agent_code=AgentCode.REPORT,
        )
        db.add(execution)
    if execution.status == AgentStatus.PROCESSING:
        raise RuntimeError(f"Agent 5 is already processing analysis {analysis_id}")

    execution.status = AgentStatus.PROCESSING
    execution.output_json = None
    execution.error_message = None
    execution.model = settings.active_llm_model
    # execution.prompt_version = "agent-5-v1"
    execution.prompt_version = "agent-5-v2"  # facts from Agents 3-4, LLM writes the text
    execution.started_at = datetime.now(timezone.utc)
    execution.finished_at = None
    db.commit()

    try:
        report = await run_agent_5(
            agent_1_output=agent_1_output,
            agent_2_output=agent_2_output,
            agent_3_output=agent_3_output,
            agent_4_output=agent_4_output,
        )
        output = report.to_db_format()
        execution.status = AgentStatus.COMPLETED
        execution.output_json = output
        execution.finished_at = datetime.now(timezone.utc)
        execution.error_message = None
        analysis.report = json.dumps(output, ensure_ascii=False)
        db.commit()
    except Exception as exc:
        db.rollback()
        failed_execution = (
            db.query(AgentExecution)
            .filter(
                AgentExecution.analysis_id == analysis_id,
                AgentExecution.agent_code == AgentCode.REPORT,
            )
            .first()
        )
        if failed_execution is not None:
            failed_execution.status = AgentStatus.ERROR
            failed_execution.output_json = None
            failed_execution.error_message = str(exc)
            failed_execution.finished_at = datetime.now(timezone.utc)
            db.commit()
        raise

    logger.info(f"Stored report in analysis.report for analysis {analysis_id}")
    return output