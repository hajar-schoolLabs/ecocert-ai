"""Pydantic schema for Agent 5 output - report validation."""
from typing import List, Literal

from pydantic import BaseModel, Field, field_validator


class ReportResult(BaseModel):
    """Structured output of Agent 5 - Report Agent."""
    factory_summary: str = Field(..., description="Brief description of factory and standard")
    analysis: List[str] = Field(
        ..., description="List of analysis points (each a complete sentence)"
    )
    compliant_pollutants: List[str] = Field(
        default_factory=list, description="Pollutants within thresholds"
    )
    non_compliant_pollutants: List[str] = Field(
        default_factory=list, description="Pollutants exceeding thresholds"
    )
    inconsistencies: List[str] = Field(
        default_factory=list, description="Detected inconsistencies (empty if none)"
    )
    # permit_status: Literal["valid", "expired", "missing"] = Field(
    #     ..., description="'valid', 'expired', or 'missing'"
    # )
    # "needs_review": Agent 3 found the permit but could not read its date or name
    # (the same case Agent 4 sends to review).
    permit_status: Literal["valid", "expired", "missing", "needs_review"] = Field(
        ..., description="'valid', 'expired', 'missing', or 'needs_review'"
    )
    inspection_status: Literal["compliant", "non_compliant", "needs_review"] = Field(
        ..., description="'compliant', 'non_compliant', or 'needs_review'"
    )
    score: int = Field(..., ge=0, le=100, description="Score 0-100 from Agent 4")
    # recommendation: Literal["favorable", "conditionnelle", "defavorable"] = Field(
    #     ..., description="'favorable', 'conditionnelle', or 'defavorable'"
    # )
    # English values, the same as Agent 4 and the database enum (Recommendation)
    recommendation: Literal["FAVORABLE", "CONDITIONAL", "UNFAVORABLE"] = Field(
        ..., description="'FAVORABLE', 'CONDITIONAL', or 'UNFAVORABLE'"
    )
    decision: Literal["Certified", "Conditional", "Rejected"] = Field(
        ..., description="'Certified', 'Conditional', or 'Rejected'"
    )
    conclusion: str = Field(
        ..., description="Final conclusion in 2-3 sentences"
    )

    @field_validator("recommendation", mode="before")
    @classmethod
    def upper_case_recommendation(cls, value):
        """The model may write "favorable": accept it as "FAVORABLE"."""
        return value.strip().upper() if isinstance(value, str) else value

    def to_db_format(self) -> dict:
        """Convert to the JSON object stored in the analysis report field."""
        return self.model_dump()