"""
Agent 1 - Standard Criteria Agent
Extracts structured emission thresholds from a certification standard PDF.

Runs ONCE per StandardVersion creation. Result is cached in StandardVersion.extracted_criteria.
"""
import json
from pathlib import Path

from loguru import logger

from app.core.config import settings
from app.agents.output_schemas.agent_1_schema import StandardCriteria

# ─── Load prompt from file ───
PROMPT_PATH = Path(__file__).parent / "prompts" / "agent_1_standard.txt"


def _load_prompt() -> str:
    with open(PROMPT_PATH, "r", encoding="utf-8") as f:
        return f.read()


def _truncate_text(text: str, max_chars: int = 12000) -> str:
    """Truncate to stay within LLM context window."""
    if len(text) <= max_chars:
        return text
    logger.warning(f"Document too long ({len(text)} chars), truncating to {max_chars}")
    return text[:max_chars]


def run_agent_1(document_text: str) -> StandardCriteria:
    """
    Execute Agent 1 on the extracted PDF text.

    Args:
        document_text: Raw text extracted from the regulation PDF

    Returns:
        StandardCriteria: Validated structured criteria

    Raises:
        ValueError: If LLM returns invalid JSON or fails schema validation
        RuntimeError: If Ollama is not reachable
    """
    if not document_text or len(document_text.strip()) < 50:
        raise ValueError("Document text is empty or too short to analyze")

    prompt_template = _load_prompt()
    truncated_text = _truncate_text(document_text)
    prompt = prompt_template.replace("{document_text}", truncated_text)

    logger.info(f" Agent 1 - Calling Ollama ({settings.OLLAMA_MODEL})")
    logger.info(f" Document size: {len(truncated_text)} chars")

    try:
        import ollama

        client = ollama.Client(host=settings.OLLAMA_HOST)
        response = client.chat(
                model=settings.OLLAMA_MODEL,
                messages=[{"role": "user", "content": prompt}],
                format="json",  # Force JSON output
                options={
                    "temperature": 0.1,  # Low temperature for factual extraction
                    "num_predict": 1000,
                },
            )
    except Exception as e:
        logger.error(f"❌ Ollama call failed: {e}")
        raise RuntimeError(f"Ollama unreachable: {e}")

    raw_content = response["message"]["content"]
    logger.debug(f"Raw LLM response: {raw_content[:500]}...")

    # Parse JSON
    try:
        parsed = json.loads(raw_content)
    except json.JSONDecodeError as e:
        logger.error(f"❌ Invalid JSON from LLM: {e}")
        logger.error(f"Raw content: {raw_content}")
        raise ValueError(f"LLM returned invalid JSON: {e}")

    # Validate with Pydantic
    try:
        criteria = StandardCriteria(**parsed)
    except Exception as e:
        logger.error(f"❌ Pydantic validation failed: {e}")
        logger.error(f"Parsed content: {parsed}")
        raise ValueError(f"Schema validation failed: {e}")

    logger.info(f"✅ Agent 1 success - extracted {len(criteria.pollutants)} pollutants")
    logger.info(f"   Standard: {criteria.standard_name}")
    logger.info(f"   Sector: {criteria.sector}")
    for p, v in criteria.pollutants.items():
        logger.info(f"   {p}: {v} mg/Nm3")

    return criteria