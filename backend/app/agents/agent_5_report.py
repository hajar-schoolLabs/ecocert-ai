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


# ─── Facts copied from Agents 3 and 4 (never written by the LLM) ───
# With mistral the report failed: it copied the example of the prompt (score 92,
# "FAVORABLE", "Certified") or wrote values outside the lists ("Not specified").
# These fields are facts already computed by Agents 3 and 4, so the code fills
# them and the LLM only writes the text (factory_summary, analysis, conclusion).
DECISION_TO_RECOMMENDATION = {
    "Certified": "FAVORABLE",
    "Conditional": "CONDITIONAL",
    "Rejected": "UNFAVORABLE",
}
# Agent 3 status values, the same sets Agent 4 uses (agent_4_schema.py)
PERMIT_VALID_STATUSES = {"valid", "not_expired_on_evaluation_date"}
PERMIT_EXPIRED_STATUSES = {"expired"}
INSPECTION_CHECKED_STATUSES = {"facts_extracted", "compliant"}
INSPECTION_FAILED_STATUSES = {"non_compliant"}
# Entries of Agent 4 compliant / non_compliant lists that are not pollutants
NOT_POLLUTANTS = {"permit", "inspection", "coherence", "documents", "history", "additional"}


def _find_document(agent_3_output: dict, doc_type: str) -> dict | None:
    for document in agent_3_output.get("documents") or []:
        if isinstance(document, dict) and document.get("type") == doc_type:
            return document
    return None


def _permit_status(agent_3_output: dict) -> str:
    permit = _find_document(agent_3_output, "permit")
    status = str((permit or {}).get("status") or "missing").lower()
    if status in PERMIT_VALID_STATUSES:
        return "valid"
    if status in PERMIT_EXPIRED_STATUSES:
        return "expired"
    if status == "missing":
        return "missing"
    return "needs_review"  # date not found, other factory name, unreadable file...


def _inspection_status(agent_3_output: dict) -> str:
    inspection = _find_document(agent_3_output, "inspection_report")
    if inspection is None:
        return "needs_review"
    status = str(inspection.get("status") or "").lower()
    if status in INSPECTION_CHECKED_STATUSES and not inspection.get("violations"):
        return "compliant"
    if status in INSPECTION_CHECKED_STATUSES | INSPECTION_FAILED_STATUSES:
        return "non_compliant"
    return "needs_review"


def _pollutant_lists(agent_4_output: dict) -> tuple[list[str], list[str]]:
    """Compliant and non-compliant pollutants, as Agent 4 decided them."""
    results = agent_4_output.get("criteria_results") or []
    if results:
        compliant = [r["code"] for r in results if r.get("compliance_status") == "COMPLIANT"]
        non_compliant = [r["code"] for r in results if r.get("compliance_status") == "NON_COMPLIANT"]
        return compliant, non_compliant
    compliant = [c for c in agent_4_output.get("compliant") or [] if c not in NOT_POLLUTANTS]
    non_compliant = [c for c in agent_4_output.get("non_compliant") or [] if c not in NOT_POLLUTANTS]
    return compliant, non_compliant


def _inconsistency_texts(agent_3_output: dict) -> list[str]:
    """One sentence per inconsistency found by Agent 3."""
    texts = []
    for item in agent_3_output.get("inconsistencies") or []:
        if not isinstance(item, dict):
            continue
        unit = item.get("declared_unit") or item.get("measured_unit") or ""
        text = f"{item.get('type', 'inconsistency')}"
        if item.get("pollutant"):
            text += f" for {item['pollutant']}"
        if item.get("declared") is not None or item.get("measured") is not None:
            text += f": declared {item.get('declared')} {unit}, measured {item.get('measured')} {unit}".rstrip()
        if item.get("severity"):
            text += f" (severity: {item['severity']})"
        if item.get("is_indicative"):
            text += " - indicative only"
        texts.append(text)
    return texts


def _number(value) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _pollutant_details(agent_4_output: dict) -> list[dict]:
    """For each pollutant: value, limit, gap to the limit and points won (spec §9)."""
    details = []
    for row in agent_4_output.get("criteria_results") or []:
        if not isinstance(row, dict) or not row.get("code"):
            continue
        code, unit = row["code"], row.get("unit") or ""
        value = _number(row.get("retained_value", row.get("declared_value")))
        limit = _number(row.get("limit"))
        gap = round((value - limit) / limit * 100, 1) if value is not None and limit else None
        points, max_points = _number(row.get("points")) or 0.0, _number(row.get("max_points")) or 0.0
        status = row.get("compliance_status") or "UNDETERMINED"
        if value is None:
            explanation = f"{code}: no value declared, so it needs review and wins 0 of {max_points:g} points."
        else:
            side = f"{abs(gap):g}% {'above' if gap > 0 else 'below'} the limit" if gap is not None else "compared with the limit"
            explanation = (
                f"{code}: {value:g} {unit} is {side} of {limit:g} {unit}: "
                f"{points:g} of {max_points:g} points."
            ).replace("  ", " ")
        if row.get("is_blocking") and status == "NON_COMPLIANT":
            explanation += " Blocking criterion: the request cannot be certified."
        details.append({
            "code": code, "unit": unit or None, "value": value, "limit": limit,
            "gap_percent": gap, "compliance_status": status, "points": points,
            "max_points": max_points, "is_blocking": bool(row.get("is_blocking")),
            "explanation": explanation,
        })
    return details


def _facts_from_agents(agent_3_output: dict, agent_4_output: dict) -> dict:
    """Report fields that are copied from Agents 3 and 4, not written by the LLM."""
    score = agent_4_output.get("overall_score")
    decision = agent_4_output.get("decision")
    if score is None or decision not in DECISION_TO_RECOMMENDATION:
        raise ValueError("Agent 4 output has no overall_score or no valid decision")
    compliant, non_compliant = _pollutant_lists(agent_4_output)
    return {
        "score": round(score),
        "decision": decision,
        "recommendation": agent_4_output.get("recommendation")
        or DECISION_TO_RECOMMENDATION[decision],
        "compliant_pollutants": compliant,
        "non_compliant_pollutants": non_compliant,
        "inconsistencies": _inconsistency_texts(agent_3_output),
        "permit_status": _permit_status(agent_3_output),
        "inspection_status": _inspection_status(agent_3_output),
        "pollutant_details": _pollutant_details(agent_4_output),
        "score_breakdown": {
            key: float(value) for key, value in (agent_4_output.get("score_breakdown") or {}).items()
            if _number(value) is not None
        },
    }


def _text_fields(parsed: dict, agent_1_output: dict, agent_4_output: dict, facts: dict) -> dict:
    """The text written by the LLM, with a plain fallback when a field is empty."""
    summary = parsed.get("factory_summary")
    if not isinstance(summary, str) or not summary.strip():
        summary = f"Evaluation against the standard {agent_1_output.get('standard_name') or 'applied'}."

    analysis = parsed.get("analysis")
    if isinstance(analysis, str):
        analysis = [analysis]
    analysis = [str(point).strip() for point in analysis or [] if str(point).strip()]
    if not analysis:
        analysis = [
            r.get("justification") for r in agent_4_output.get("criteria_results") or []
            if r.get("justification")
        ] or ["No detailed analysis was produced."]

    conclusion = parsed.get("conclusion")
    if not isinstance(conclusion, str) or not conclusion.strip():
        conclusion = (
            f"The overall score is {facts['score']}/100 and the decision is "
            f"{facts['decision']} (recommendation {facts['recommendation']})."
        )
    return {"factory_summary": summary, "analysis": analysis, "conclusion": conclusion}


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

    # The facts are computed first so the LLM text describes the same values.
    facts = _facts_from_agents(agent_3_output, agent_4_output)

    prompt_template = _load_prompt()
    prompt = prompt_template.replace(
        "{report_facts}", json.dumps(facts, ensure_ascii=False)
    ).replace(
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
            # "Repair the text into exactly one valid Agent 5 certification report JSON object. "
            # "Copy the Agent 4 score and decision exactly. Return ONLY JSON.\n"
            "Repair the text into exactly one valid JSON object with the keys "
            '"factory_summary" (string), "analysis" (list of strings) and "conclusion" (string). '
            "Return ONLY JSON.\n"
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
            # raise ValueError(
            #     f"LLM returned invalid JSON and repair failed: {repair_error}"
            # ) from e
            # The facts come from Agents 3 and 4, so the report can still be built:
            # only the text falls back to plain sentences (see _text_fields).
            logger.warning(f"Agent 5 repair failed ({repair_error}); using the plain text fallback")
            parsed = {}

    # The facts come from Agents 3 and 4; the LLM only writes the text.
    parsed = {**_text_fields(parsed, agent_1_output, agent_4_output, facts), **facts}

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