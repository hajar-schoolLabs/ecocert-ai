"""
Agent 5 - Report Agent
Generates a clear, explainable certification report from Agents 1-4 outputs.

Uses Mistral 7B via Ollama with temperature 0.3 (slightly higher for natural language).
"""
import json
from pathlib import Path

import ollama
from loguru import logger

from app.core.config import settings
from app.agents.output_schemas.agent_5_schema import ReportResult

PROMPT_PATH = Path(__file__).parent / "prompts" / "agent_5_report.txt"


def _load_prompt() -> str:
    with open(PROMPT_PATH, "r", encoding="utf-8") as f:
        return f.read()


async def run_agent_5(
    agent_1_output: dict,
    agent_2_output: dict,
    agent_3_output: dict,
    agent_4_output: dict,
) -> ReportResult:
    """
    Execute Agent 5 to generate the final certification report.

    Args:
        agent_1_output: Standard criteria (from cache or DB)
        agent_2_output: Declared emissions (from analysis.agent_2_output)
        agent_3_output: Document verification (from analysis.agent_3_output)
        agent_4_output: Score and decision (from Agent 4 in-memory)

    Returns:
        ReportResult: Validated structured report

    Raises:
        ValueError: If LLM returns invalid JSON or fails schema validation
        RuntimeError: If Ollama is not reachable
    """
    prompt_template = _load_prompt()
    prompt = prompt_template.replace(
        "{agent_1_output}", json.dumps(agent_1_output, ensure_ascii=False)
    ).replace(
        "{agent_2_output}", json.dumps(agent_2_output, ensure_ascii=False)
    ).replace(
        "{agent_3_output}", json.dumps(agent_3_output, ensure_ascii=False)
    ).replace(
        "{agent_4_output}", json.dumps(agent_4_output, ensure_ascii=False)
    )

    logger.info("🤖 Agent 5 - Calling Ollama for report generation")
    logger.info(f"   Score from Agent 4: {agent_4_output.get('overall_score')}")
    logger.info(f"   Decision from Agent 4: {agent_4_output.get('decision')}")

    try:
        response = ollama.chat(
            model=settings.OLLAMA_MODEL,
            messages=[{"role": "user", "content": prompt}],
            format="json",
            options={
                "temperature": 0.3,  # Slightly higher for natural language
                "num_predict": 2000,  # Reports are longer
            },
        )
    except Exception as e:
        logger.error(f"❌ Ollama call failed: {e}")
        raise RuntimeError(f"Ollama unreachable: {e}")

    raw_content = response["message"]["content"]
    logger.debug(f"Raw LLM response (first 500 chars): {raw_content[:500]}...")

    # Parse JSON
    try:
        parsed = json.loads(raw_content)
    except json.JSONDecodeError as e:
        logger.error(f"❌ Invalid JSON from LLM: {e}")
        logger.error(f"Raw content: {raw_content}")
        raise ValueError(f"LLM returned invalid JSON: {e}")

    # Validate with Pydantic
    try:
        report = ReportResult(**parsed)
    except Exception as e:
        logger.error(f"❌ Pydantic validation failed: {e}")
        logger.error(f"Parsed content: {parsed}")
        raise ValueError(f"Schema validation failed: {e}")

    logger.info(f"✅ Agent 5 success - report generated")
    logger.info(f"   Recommendation: {report.recommendation}")
    logger.info(f"   Decision: {report.decision}")
    logger.info(f"   Analysis points: {len(report.analysis)}")

    return report