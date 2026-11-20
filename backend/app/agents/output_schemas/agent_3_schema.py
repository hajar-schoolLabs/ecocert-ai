"""Structured output models for Agent 3 document verification."""

from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Agent3OutputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EvidenceReference(Agent3OutputModel):
    source_key: str | None = None
    page: int | None = Field(default=None, ge=1)
    row: int | None = Field(default=None, ge=1)
    quote: str | None = None


class DocumentCitation(Agent3OutputModel):
    page: int = Field(ge=1)
    quote: str = Field(min_length=1)


class ExtractedViolation(Agent3OutputModel):
    text: str = Field(min_length=1)
    evidence: DocumentCitation


class ExtractedDocumentFacts(Agent3OutputModel):
    factory_name: str | None = Field(default=None, min_length=1)
    factory_name_evidence: DocumentCitation | None = None
    document_reference: str | None = Field(default=None, min_length=1)
    document_reference_evidence: DocumentCitation | None = None
    issue_date: date | None = None
    issue_date_evidence: DocumentCitation | None = None
    expiry_date: date | None = None
    expiry_date_evidence: DocumentCitation | None = None
    inspection_date: date | None = None
    inspection_date_evidence: DocumentCitation | None = None
    conclusion: str | None = Field(default=None, min_length=1)
    conclusion_evidence: DocumentCitation | None = None
    violations: list[ExtractedViolation] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_fact_evidence(self):
        fact_fields = (
            "factory_name",
            "document_reference",
            "issue_date",
            "expiry_date",
            "inspection_date",
            "conclusion",
        )
        for field_name in fact_fields:
            if (
                getattr(self, field_name) is not None
                and getattr(self, f"{field_name}_evidence") is None
            ):
                raise ValueError(f"{field_name} requires a source citation")
        return self


class SensorCoverage(Agent3OutputModel):
    pollutant: str | None = None
    period_start: date | None = Field(
        default=None,
        description="First date with a usable, non-duplicate sensor value.",
    )
    period_end: date | None = Field(
        default=None,
        description="Last date with a usable, non-duplicate sensor value.",
    )
    requested_period_start: date | None = None
    requested_period_end: date | None = None
    mean_value: float | None = Field(
        default=None,
        allow_inf_nan=False,
        description="Mean of valid daily values; indicative when coverage is incomplete.",
    )
    unit: str | None = None
    expected_days: int | None = Field(default=None, ge=0)
    available_days: int | None = Field(
        default=None,
        ge=0,
        description="Number of distinct days used in the mean.",
    )
    missing_days: int | None = Field(default=None, ge=0)
    duplicate_days: int | None = Field(default=None, ge=0)
    unusable_days: int | None = Field(default=None, ge=0)
    invalid_date_records: int | None = Field(default=None, ge=0)
    coverage_complete: bool | None = None

    @model_validator(mode="after")
    def validate_period_order(self):
        if (
            self.period_start is not None
            and self.period_end is not None
            and self.period_start > self.period_end
        ):
            raise ValueError("sensor coverage period start must not be after end")
        return self


class DocumentFinding(Agent3OutputModel):
    type: str = Field(min_length=1)
    status: str = Field(
        min_length=1,
        description="Documentary finding; values remain open until the status vocabulary is agreed."
    )
    factory_name: str | None = None
    document_reference: str | None = None
    expiry_date: date | None = None
    issue_date: date | None = None
    inspection_date: date | None = None
    source_key: str | None = None
    evidence: list[EvidenceReference] = Field(default_factory=list)
    conclusion: str | None = None
    violations: list[str] = Field(default_factory=list)
    review_reasons: list[str] = Field(default_factory=list)
    sensor_coverage: list[SensorCoverage] = Field(default_factory=list)


class Agent2ReviewFlag(Agent3OutputModel):
    pollutant: str | None = None
    needs_review: bool | None = None
    reason: str | None = None
    evidence: EvidenceReference | None = None


class InconsistencyFinding(Agent3OutputModel):
    type: str = Field(min_length=1)
    pollutant: str | None = None
    declared: float | None = Field(default=None, allow_inf_nan=False)
    measured: float | None = Field(default=None, allow_inf_nan=False)
    is_indicative: bool = Field(
        default=False,
        description="True when incomplete sensor coverage makes the difference indicative.",
    )
    severity: str | None = Field(
        default=None,
        min_length=1,
        description="Nullable until severity rules are defined.",
    )
    declared_unit: str | None = None
    measured_unit: str | None = None
    declared_period: str | None = None
    measured_period: str | None = None
    declared_aggregation: str | None = None
    measured_aggregation: str | None = None
    declared_evidence: EvidenceReference | None = None
    measured_evidence: EvidenceReference | None = None
    sensor_coverage: SensorCoverage | None = None
    review_reasons: list[str] = Field(default_factory=list)


class Agent3VerificationOutput(Agent3OutputModel):
    documents: list[DocumentFinding]
    inconsistencies: list[InconsistencyFinding]
    documentary_status: str = Field(
        min_length=1,
        description="Documentary status only; not a certification decision."
    )
    agent_2_review_flags: list[Agent2ReviewFlag] = Field(default_factory=list)
    warnings: list[Any] | None = None
