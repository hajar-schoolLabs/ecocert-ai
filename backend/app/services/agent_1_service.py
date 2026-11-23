"""Service layer: links Agent 1 to DB and stores extracted criteria."""
import os
# from typing import Any  # unused

import pdfplumber
from loguru import logger
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.standard_version import StandardVersion


def _extract_pdf_text(pdf_path: str, max_pages: int = 30) -> str:
    """Extract text from PDF using pdfplumber."""
    if not os.path.exists(pdf_path):
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    text_parts = []
    with pdfplumber.open(pdf_path) as pdf:
        total_pages = min(len(pdf.pages), max_pages)
        logger.info(f"Extracting text from {total_pages}/{len(pdf.pages)} pages")

        for i, page in enumerate(pdf.pages):
            page_text = page.extract_text() or ""
            text_parts.append(page_text)
            if i + 1 >= max_pages:
                break

    full_text = "\n\n".join(text_parts).strip()
    logger.info(f"   Extracted {len(full_text)} characters")
    if len(full_text) < 50:
        raise ValueError(
            "Document contains no extractable text (scanned PDF? OCR is not supported)."
        )
    return full_text


def execute_agent_1_for_version(
    db: Session, standard_id: int, version_number: int
) -> dict:
    """
    Run Agent 1 on a StandardVersion:
    1. Read the source PDF from storage
    2. Extract text with pdfplumber
    3. Call Agent 1 (LLM)
    4. Store result in StandardVersion.extracted_criteria
    5. Save only the extracted standard criteria
    """
    # 1. Find the version
    version = (
        db.query(StandardVersion)
        .filter(
            StandardVersion.standard_id == standard_id,
            StandardVersion.version_number == version_number,
        )
        .first()
    )
    if not version:
        raise ValueError(f"Version {version_number} not found for standard {standard_id}")

    if not version.source_document_key:
        raise ValueError(f"No PDF attached to version {version_number}")

    # 2. Read PDF from storage
    pdf_path = os.path.join(settings.UPLOAD_DIR, version.source_document_key)
    logger.info(f"Reading PDF: {pdf_path}")

    # 3. Extract text
    document_text = _extract_pdf_text(pdf_path)

    # Import the optional AI dependency only when the feature is used.
    from app.agents.agent_1_std import run_agent_1

    # 4. Run Agent 1
    criteria = run_agent_1(document_text)

    # 5. Store in DB
    version.extracted_criteria = criteria.to_db_format()
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise

    logger.info(f"Stored extracted_criteria in DB for version {version.id}")
    return criteria.to_db_format()