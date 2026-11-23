"""
Agent 5 - Report Agent
Generates a clear, explainable certification report from Agents 1-4 outputs.

Uses Mistral 7B via Ollama with temperature 0.3 (slightly higher for natural language).
"""
import json
import re
from pathlib import Path

from loguru import logger

from app.core.config import settings
from app.agents.output_schemas.agent_5_schema import ReportResult

PROMPT_PATH = Path(__file__).parent / "prompts" / "agent_5_report.txt"


def _load_prompt() -> str:
    with open(PROMPT_PATH, "r", encoding="utf-8") as f:
        return f.read()


def _get_ollama_client():
    import ollama

    return ollama.Client(host=settings.OLLAMA_HOST)


def _parse_report_json(raw_content: str) -> dict:
    content = raw_content.strip()
    if content.startswith("```"):
        content = re.sub(r"^```(?:json)?\s*", "", content, flags=re.IGNORECASE)
        content = re.sub(r"\s*```$", "", content)
        content = content.strip()

    start = content.find("{")
    if start >= 0:
        try:
            parsed, _ = json.JSONDecoder().raw_decode(content[start:])
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    try:
        parsed = json.loads(content)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    raise ValueError("LLM returned invalid JSON: no valid report object found")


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
    inputs = {
        "agent_1": agent_1_output,
        "agent_2": agent_2_output,
        "agent_3": agent_3_output,
        "agent_4": agent_4_output,
    }
    empty_inputs = [name for name, value in inputs.items() if not value]
    if empty_inputs:
        raise ValueError(f"Agent outputs cannot be empty: {', '.join(empty_inputs)}")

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
        client = _get_ollama_client()
        response = client.chat(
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
        parsed = _parse_report_json(raw_content)
    except ValueError as e:
        logger.warning("Primary Agent 5 JSON response was malformed; requesting repair")
        repair_prompt = (
            "Repair the text into exactly one valid Agent 5 certification report JSON object. "
            "Copy the Agent 4 score and decision exactly. Return ONLY JSON.\n"
            f"{raw_content}"
        )
        try:
            repair_response = client.chat(
                model=settings.OLLAMA_MODEL,
                messages=[{"role": "user", "content": repair_prompt}],
                format="json",
                options={"temperature": 0.0, "num_predict": 2000},
            )
            parsed = _parse_report_json(
                repair_response["message"]["content"].strip()
            )
        except Exception as repair_error:
            logger.error(f"❌ Invalid JSON from LLM: {e}")
            logger.error(f"Raw content: {raw_content}")
            raise ValueError(
                f"LLM returned invalid JSON and repair failed: {repair_error}"
            ) from e

    # Validate with Pydantic
    try:
        report = ReportResult(**parsed)
    except Exception as e:
        logger.error(f"❌ Pydantic validation failed: {e}")
        logger.error(f"Parsed content: {parsed}")
        raise ValueError(f"Schema validation failed: {e}")

    expected_score = agent_4_output.get("overall_score")
    # if report.score != expected_score:
    # Agent 4 gives a score with 2 decimals (82.67) and the report keeps a whole
    # number (ReportResult.score is an int), so compare with the rounded score.
    if expected_score is None or report.score != round(expected_score):
        raise ValueError(
            f"Agent 5 score {report.score} does not match Agent 4 score {expected_score}"
        )
    expected_decision = agent_4_output.get("decision")
    if report.decision != expected_decision:
        raise ValueError(
            "Agent 5 decision does not match Agent 4 decision"
        )

    # logger.info(f"✅ Agent 5 success - report generated")
    logger.info("✅ Agent 5 success - report generated")  # no placeholder: plain string
    logger.info(f"   Recommendation: {report.recommendation}")
    logger.info(f"   Decision: {report.decision}")
    logger.info(f"   Analysis points: {len(report.analysis)}")

    return report