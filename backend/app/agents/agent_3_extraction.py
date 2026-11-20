"""Ollama-backed extraction of cited facts from permit and inspection PDFs."""

from pathlib import Path
from typing import Sequence

from loguru import logger
from pydantic import ValidationError

from app.agents.document_readers import PDFPageText
from app.agents.output_schemas.agent_3_schema import ExtractedDocumentFacts
from app.core.config import settings


PROMPT_PATH = Path(__file__).parent / "prompts" / "agent_3_document_facts.txt"
SUPPORTED_DOCUMENT_TYPES = {"permit", "inspection_report"}


def _load_prompt() -> str:
    with open(PROMPT_PATH, "r", encoding="utf-8") as prompt_file:
        return prompt_file.read()


def run_agent_3_document_extraction(
    document_type: str,
    pages: Sequence[PDFPageText],
) -> ExtractedDocumentFacts:
    """Extract cited document facts with the configured Ollama model."""
    if document_type not in SUPPORTED_DOCUMENT_TYPES:
        raise ValueError(f"Unsupported document type: {document_type}")
    if not pages:
        raise ValueError("Document has no readable pages")
    if not any(page.text.strip() for page in pages):
        raise ValueError("Document contains no extractable text")

    document_pages = "\n\n".join(
        f"--- PAGE {page.page_number} ---\n{page.text}" for page in pages
    )
    prompt = (
        _load_prompt()
        .replace("{document_type}", document_type)
        .replace("{document_pages}", document_pages)
    )

    logger.info(
        "Agent 3 - Extracting facts with Ollama model {} from {} pages",
        settings.OLLAMA_MODEL,
        len(pages),
    )

    try:
        import ollama

        client = ollama.Client(host=settings.OLLAMA_HOST)
        response = client.chat(
            model=settings.OLLAMA_MODEL,
            messages=[{"role": "user", "content": prompt}],
            format=ExtractedDocumentFacts.model_json_schema(),
            options={"temperature": 0.1, "num_predict": 1200},
        )
    except Exception as exc:
        logger.error("Agent 3 Ollama call failed: {}", exc)
        raise RuntimeError(f"Ollama unavailable for Agent 3: {exc}") from exc

    try:
        raw_content = response["message"]["content"]
    except (KeyError, TypeError) as exc:
        raise RuntimeError("Ollama returned an unexpected response") from exc

    try:
        return ExtractedDocumentFacts.model_validate_json(raw_content)
    except (ValidationError, ValueError, TypeError) as exc:
        logger.error("Agent 3 received invalid structured document facts: {}", exc)
        raise ValueError(f"Invalid document facts from Ollama: {exc}") from exc
