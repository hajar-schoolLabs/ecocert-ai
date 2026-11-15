"""Service layer: wires Agent 5 to DB (store report in analysis.rapport)."""
from loguru import logger
from sqlalchemy.orm import Session

from app.models.analysis import Analysis
from app.agents.agent_5_report import run_agent_5


def execute_agent_5_for_analysis(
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

    # 2. Run Agent 5
    report = run_agent_5(
        agent_1_output=agent_1_output,
        agent_2_output=agent_2_output,
        agent_3_output=agent_3_output,
        agent_4_output=agent_4_output,
    )

    # 3. Store in DB
    analysis.rapport = report.to_db_format()
    db.commit()

    logger.info(f"💾 Stored report in analysis.rapport for analysis {analysis_id}")
    return report.to_db_format()