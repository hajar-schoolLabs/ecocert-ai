"""Pydantic schema for Agent 5 output - report validation."""
from typing import List, Optional
from pydantic import BaseModel, Field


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
    permit_status: str = Field(
        ..., description="'valid', 'expired', or 'missing'"
    )
    inspection_status: str = Field(
        ..., description="'compliant', 'non_compliant', or 'needs_review'"
    )
    score: int = Field(..., ge=0, le=100, description="Score 0-100 from Agent 4")
    recommendation: str = Field(
        ..., description="'favorable', 'conditionnelle', or 'defavorable'"
    )
    decision: str = Field(
        ..., description="'Certified', 'Conditional', or 'Rejected'"
    )
    conclusion: str = Field(
        ..., description="Final conclusion in 2-3 sentences"
    )

    def to_db_format(self) -> dict:
        """Convert to format stored in analysis.rapport (JSONB)."""
        return self.model_dump()