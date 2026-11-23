"""
Agent 1 - Standard Criteria Agent
Extracts structured emission thresholds from a certification standard PDF.

Runs ONCE per StandardVersion creation. Result is cached in StandardVersion.extracted_criteria.
"""
import json
import re
from pathlib import Path

from loguru import logger

from app.core.config import settings
from app.agents.output_schemas.agent_1_schema import StandardCriteria

# ─── Load prompt from file ───
PROMPT_PATH = Path(__file__).parent / "prompts" / "agent_1_standard.txt"


def _load_prompt() -> str:
    with open(PROMPT_PATH, "r", encoding="utf-8") as f:
        return f.read()


def _select_relevant_text(text: str, max_chars: int = 12000) -> str:
    """Keep the introduction and emission-related sections from the full document."""
    if len(text) <= max_chars:
        return text

    anchor_pattern = re.compile(
        r"\b(?:NOx|SO2|PM|HCl|HF|TOC)\b|"
        r"particulate matter|mg\s*/\s*Nm(?:3|³)|"
        r"emission limits?|stack emissions?",
        re.IGNORECASE,
    )
    windows = []
    for match in anchor_pattern.finditer(text):
        start = max(0, match.start() - 700)
        end = min(len(text), match.end() + 900)
        windows.append((start, end))

    ranked_windows = sorted(
        windows,
        key=lambda window: (
            -bool(
                re.search(
                    r"mg\s*/\s*Nm(?:3|³)",
                    text[window[0] : window[1]],
                    re.IGNORECASE,
                )
            ),
            -len(
                re.findall(
                    r"mg\s*/\s*Nm(?:3|³)|NOx|SO2|PM|HCl|HF|TOC",
                    text[window[0] : window[1]],
                    re.IGNORECASE,
                )
            ),
            window[0],
        ),
    )
    introduction_size = min(2000, max_chars // 4)
    selected = [(0, introduction_size)]
    remaining = max_chars - introduction_size
    separator_size = len("\n\n[... relevant section ...]\n\n")
    for start, end in ranked_windows:
        if start < introduction_size:
            start = introduction_size
        if start >= end or remaining <= 0:
            continue
        if any(start < selected_end and end > selected_start
               for selected_start, selected_end in selected):
            continue
        length = min(end - start, remaining - separator_size)
        if length <= 0:
            break
        selected.append((start, start + length))
        remaining -= length + separator_size

    selected.sort()
    result = "\n\n[... relevant section ...]\n\n".join(
        text[start:end] for start, end in selected
    )
    if len(result) > max_chars:
        result = result[:max_chars]
    logger.warning(
        f"Document too long ({len(text)} chars), selected {len(result)} relevant chars"
    )
    return result


def _close_open_structures(text: str) -> str:
    """Add the missing closing quotes, } and ] of a JSON cut by num_predict."""
    stack: list[str] = []
    in_string = False
    escaped = False
    for char in text:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char in "{[":
            stack.append("}" if char == "{" else "]")
        elif char in "}]" and stack:
            stack.pop()
    closed = text + ('"' if in_string else "")
    closed = re.sub(r"[,:]\s*$", "", closed.rstrip())
    return closed + "".join(reversed(stack))


def _parse_json_object(raw_content: str) -> dict:
    """
    Read the JSON object returned by the LLM, even when it is slightly broken:
    markdown fences (```json ... ```), a trailing comma, or closing } ] missing
    because the answer was cut. Raises ValueError when no object can be read.
    """
    content = (raw_content or "").strip()
    if content.startswith("```"):
        content = re.sub(r"^```(?:json)?\s*", "", content, flags=re.IGNORECASE)
        content = re.sub(r"\s*```$", "", content).strip()
    start = content.find("{")
    if start < 0:
        raise ValueError("LLM returned invalid JSON: no JSON object found")
    content = content[start:]

    def without_trailing_commas(text: str) -> str:
        return re.sub(r",\s*([}\]])", r"\1", text)

    candidates = [content, without_trailing_commas(content)]
    candidates.append(without_trailing_commas(_close_open_structures(candidates[-1])))
    last_error: Exception | None = None
    for candidate in candidates:
        try:
            parsed, _ = json.JSONDecoder().raw_decode(candidate)
        except json.JSONDecodeError as exc:
            last_error = exc
            continue
        if isinstance(parsed, dict):
            return parsed
    raise ValueError(f"LLM returned invalid JSON: {last_error}")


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
    selected_text = _select_relevant_text(document_text)
    prompt = prompt_template.replace("{document_text}", selected_text)

    logger.info(f" Agent 1 - Calling Ollama ({settings.OLLAMA_MODEL})")
    logger.info(f" Document size: {len(selected_text)} chars")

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
    # try:
    #     parsed = json.loads(raw_content)
    # except json.JSONDecodeError as e:
    #     logger.error(f"❌ Invalid JSON from LLM: {e}")
    #     logger.error(f"Raw content: {raw_content}")
    #     raise ValueError(f"LLM returned invalid JSON: {e}")
    # _parse_json_object also accepts markdown fences, a trailing comma and a
    # JSON cut by num_predict (the cases tested in test_agent_1_schema.py).
    try:
        parsed = _parse_json_object(raw_content)
    except ValueError as e:
        logger.error(f"❌ Invalid JSON from LLM: {e}")
        logger.error(f"Raw content: {raw_content}")
        raise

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