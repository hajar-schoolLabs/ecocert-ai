"""Pure orchestration of Agent 3 facts, deterministic checks, and output."""

from dataclasses import dataclass
from datetime import date
from typing import Any, Sequence

from app.agents.agent_3_checks import (
    SensorColumnMetadata,
    aggregate_sensor_readings,
    compare_emissions_to_sensors,
)
from app.agents.agent_3_extraction import run_agent_3_document_extraction
from app.agents.document_readers import CSVData, PDFPageText
from app.agents.input_schemas.agent_2_contract import Agent2Emission, Agent2Output
from app.agents.output_schemas.agent_3_schema import (
    Agent2ReviewFlag,
    Agent3VerificationOutput,
    DocumentCitation,
    DocumentFinding,
    EvidenceReference,
    ExtractedDocumentFacts,
)


@dataclass(frozen=True)
class FactoryContext:
    factory_id: int
    name: str


@dataclass(frozen=True)
class PDFDocumentInput:
    source_key: str
    pages: Sequence[PDFPageText]


@dataclass(frozen=True)
class SensorDocumentInput:
    source_key: str
    data: CSVData
    date_column: str
    pollutant_columns: Sequence[SensorColumnMetadata]


def run_agent_3(
    agent_2_output: Agent2Output | dict[str, Any],
    *,
    factory_context: FactoryContext,
    evaluation_date: date,
    permit: PDFDocumentInput | None,
    inspection: PDFDocumentInput | None,
    sensors: SensorDocumentInput | None,
    emission_source_key: str | None = None,
) -> Agent3VerificationOutput:
    """Run Agent 3 without database access or certification decisions."""
    if factory_context.factory_id <= 0:
        raise ValueError("Factory context must contain a persisted factory ID")
    if not factory_context.name.strip():
        raise ValueError("Factory context must contain a factory name")

    emission_result = (
        agent_2_output
        if isinstance(agent_2_output, Agent2Output)
        else Agent2Output.model_validate(agent_2_output)
    )
    documents = [
        _verify_pdf_document("permit", permit, factory_context, evaluation_date),
        _verify_pdf_document(
            "inspection_report", inspection, factory_context, evaluation_date
        ),
    ]

    inconsistencies = []
    if sensors is None:
        documents.append(
            DocumentFinding(
                type="sensors",
                status="missing",
                review_reasons=["Sensor data document is missing."],
            )
        )
    else:
        if not sensors.source_key:
            raise ValueError("Sensor document has no storage key")

        sensor_reasons = []
        aggregates = []
        period = emission_result.reporting_period
        if not sensors.pollutant_columns:
            sensor_reasons.append("Sensor pollutant and unit metadata is missing.")
        if period is None or period.start is None or period.end is None:
            sensor_reasons.append("Agent 2 reporting period dates are missing or invalid.")
        elif period.start > period.end:
            sensor_reasons.append("Agent 2 reporting period start is after its end.")
        if sensors.date_column not in sensors.data.headers:
            sensor_reasons.append("Sensor date column is missing from the CSV.")
        if not sensor_reasons:
            aggregates = aggregate_sensor_readings(
                sensors.data,
                period_start=period.start,
                period_end=period.end,
                date_column=sensors.date_column,
                sensor_columns=sensors.pollutant_columns,
            )
            sensor_reasons.extend(
                reason for aggregate in aggregates for reason in aggregate.review_reasons
            )
            if emission_result.status != "OK":
                sensor_reasons.append(
                    f"Agent 2 output status is {emission_result.status!r}; "
                    "sensor values were not compared."
                )
            else:
                comparisons = compare_emissions_to_sensors(
                    emission_result,
                    aggregates,
                    sensor_source_key=sensors.source_key,
                    emission_source_key=emission_source_key,
                )
                sensor_reasons.extend(
                    reason
                    for comparison in comparisons
                    for reason in comparison.review_reasons
                )
                inconsistencies = [
                    comparison.inconsistency
                    for comparison in comparisons
                    if comparison.inconsistency is not None
                ]
        if inconsistencies:
            sensor_reasons.append(
                "Observed emission and sensor values differ; human review is required."
            )
        documents.append(
            DocumentFinding(
                type="sensors",
                status="needs_review" if sensor_reasons else "data_available",
                source_key=sensors.source_key,
                sensor_coverage=[aggregate.coverage for aggregate in aggregates],
                review_reasons=_unique(sensor_reasons),
            )
        )

    review_flags = [
        Agent2ReviewFlag(
            pollutant=emission.pollutant,
            needs_review=emission.needs_review,
            evidence=_emission_evidence(emission, emission_source_key),
        )
        for emission in emission_result.emissions or []
        if emission.needs_review is not None
    ]
    needs_review = (
        any(document.status in {"missing", "needs_review", "expired"} for document in documents)
        or bool(inconsistencies)
        or any(flag.needs_review is True for flag in review_flags)
        or bool(emission_result.warnings)
        or emission_result.status != "OK"
    )

    return Agent3VerificationOutput(
        documents=documents,
        inconsistencies=inconsistencies,
        documentary_status="needs_review" if needs_review else "documents_checked",
        agent_2_review_flags=review_flags,
        warnings=emission_result.warnings,
    )


def _verify_pdf_document(
    document_type: str,
    document: PDFDocumentInput | None,
    factory_context: FactoryContext,
    evaluation_date: date,
) -> DocumentFinding:
    if document is None:
        return DocumentFinding(
            type=document_type,
            status="missing",
            review_reasons=[f"{document_type} document is missing."],
        )
    if not document.source_key:
        raise ValueError(f"{document_type} document has no storage key")

    if not document.pages or not any(page.text.strip() for page in document.pages):
        return DocumentFinding(
            type=document_type,
            status="needs_review",
            source_key=document.source_key,
            review_reasons=["Document contains no extractable text."],
        )
    facts = run_agent_3_document_extraction(document_type, document.pages)
    if document_type == "inspection_report":
        facts = facts.model_copy(
            update={"issue_date": None, "issue_date_evidence": None}
        )

    facts, citation_review_reasons = _keep_only_source_cited_facts(
        facts,
        document.pages,
    )
    review_reasons = list(citation_review_reasons)
    if facts.factory_name is None:
        review_reasons.append("Factory identity was not found in the document.")
    elif _normalize_name(facts.factory_name) != _normalize_name(factory_context.name):
        review_reasons.append(
            "Factory name in the document differs from the backend factory context."
        )

    if document_type == "permit":
        if facts.expiry_date is None:
            review_reasons.append("Permit expiry date was not found.")
            status = "needs_review"
        elif facts.expiry_date < evaluation_date:
            review_reasons.append(
                f"Permit expiry date {facts.expiry_date.isoformat()} is before "
                f"the evaluation date {evaluation_date.isoformat()}."
            )
            status = "expired"
        elif facts.expiry_date == evaluation_date:
            review_reasons.append(
                "Permit expires on the evaluation date; date-boundary treatment "
                "needs review."
            )
            status = "needs_review"
        else:
            status = "not_expired_on_evaluation_date"

        if facts.issue_date is not None and facts.issue_date > evaluation_date:
            review_reasons.append("Permit issue date is after the evaluation date.")
        if (
            facts.issue_date is not None
            and facts.expiry_date is not None
            and facts.issue_date > facts.expiry_date
        ):
            review_reasons.append("Permit issue date is after its expiry date.")
    else:
        status = "facts_extracted"
        if facts.inspection_date is None:
            review_reasons.append("Inspection date was not found.")
        elif facts.inspection_date > evaluation_date:
            review_reasons.append("Inspection date is after the evaluation date.")
        if facts.conclusion is None:
            review_reasons.append("Explicit inspection conclusion was not found.")

    if review_reasons and status not in {"expired", "needs_review"}:
        status = "needs_review"

    return DocumentFinding(
        type=document_type,
        status=status,
        factory_name=facts.factory_name,
        document_reference=facts.document_reference,
        expiry_date=facts.expiry_date,
        issue_date=facts.issue_date,
        inspection_date=facts.inspection_date,
        source_key=document.source_key,
        evidence=_document_evidence(facts, document.source_key),
        conclusion=facts.conclusion,
        violations=[violation.text for violation in facts.violations],
        review_reasons=_unique(review_reasons),
    )


def _document_evidence(
    facts: ExtractedDocumentFacts,
    source_key: str,
) -> list[EvidenceReference]:
    citations = [
        facts.factory_name_evidence,
        facts.document_reference_evidence,
        facts.issue_date_evidence,
        facts.expiry_date_evidence,
        facts.inspection_date_evidence,
        facts.conclusion_evidence,
        *(violation.evidence for violation in facts.violations),
    ]
    return [
        EvidenceReference(
            source_key=source_key,
            page=citation.page,
            quote=citation.quote,
        )
        for citation in citations
        if citation is not None
    ]


def _keep_only_source_cited_facts(
    facts: ExtractedDocumentFacts,
    pages: Sequence[PDFPageText],
) -> tuple[ExtractedDocumentFacts, list[str]]:
    page_text = {
        page.page_number: " ".join(page.text.split())
        for page in pages
    }
    updates: dict[str, Any] = {}
    review_reasons = []
    fact_fields = (
        "factory_name",
        "document_reference",
        "issue_date",
        "expiry_date",
        "inspection_date",
        "conclusion",
    )

    for field_name in fact_fields:
        value = getattr(facts, field_name)
        citation_field = f"{field_name}_evidence"
        citation = getattr(facts, citation_field)
        if value is not None and not _citation_matches(citation, page_text):
            updates[field_name] = None
            updates[citation_field] = None
            review_reasons.append(
                f"Extracted {field_name.replace('_', ' ')} could not be verified "
                "against its cited PDF text."
            )

    verified_violations = [
        violation
        for violation in facts.violations
        if _citation_matches(violation.evidence, page_text)
    ]
    if len(verified_violations) != len(facts.violations):
        updates["violations"] = verified_violations
        review_reasons.append(
            "An extracted violation could not be verified against its cited PDF text."
        )

    if not updates:
        return facts, review_reasons
    return facts.model_copy(update=updates), review_reasons


def _citation_matches(
    citation: DocumentCitation | None,
    page_text: dict[int, str],
) -> bool:
    if citation is None:
        return False
    source_text = page_text.get(citation.page)
    if source_text is None:
        return False
    return " ".join(citation.quote.split()) in source_text


def _emission_evidence(
    emission: Agent2Emission,
    source_key: str | None,
) -> EvidenceReference | None:
    if emission.source_page is None and emission.source_text is None:
        return None
    return EvidenceReference(
        source_key=source_key,
        page=emission.source_page,
        quote=emission.source_text,
    )


def _normalize_name(name: str) -> str:
    return " ".join(name.casefold().split())


def _unique(values: Sequence[str]) -> list[str]:
    return list(dict.fromkeys(values))