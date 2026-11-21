"""Pydantic schemas for Agent 4 - Scoring Agent.

Inputs are validated with the schemas of the other agents, so a format change
there is caught here instead of being misread:
- limits: StandardCriteria (Agent 1, agent_1_schema.py)
- declared emissions: EmissionReport (Agent 2, agent_2_schema.py)
- document checks: Agent3VerificationOutput (Agent 3, agent_3_schema.py)

This file holds the scoring rules and the Agent 4 result.
"""
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field, model_validator

from app.agents.output_schemas.agent_2_schema import EmissionReport
from app.agents.output_schemas.agent_3_schema import Agent3VerificationOutput

MAIN_POLLUTANTS = ("NOx", "SO2", "PM")
ADDITIONAL_POLLUTANTS = ("HCl", "HF", "TOC")

# Agent 3 status values (agent_3_verif.py) read by Agent 4
PERMIT_VALID_STATUSES = {"valid", "not_expired_on_evaluation_date"}
PERMIT_EXPIRED_STATUSES = {"expired"}
INSPECTION_CHECKED_STATUSES = {"facts_extracted", "compliant"}
INSPECTION_FAILED_STATUSES = {"non_compliant"}
MISSING_STATUS = "missing"

# Re-exported so the scoring code has one place to import its inputs from
EmissionsInput = EmissionReport
VerificationInput = Agent3VerificationOutput


# ─── Scoring rules (StandardVersion.scoring_rules, optional) ───
class ScoreWeights(BaseModel):
    pollutants: float = 40
    coherence: float = 20
    permit: float = 15
    additional: float = 10
    inspection: float = 10
    history: float = 5

    @model_validator(mode="after")
    def check_total(self):
        values = self.model_dump().values()
        if any(value < 0 for value in values):
            raise ValueError("Weights cannot be negative")
        if round(sum(values), 2) != 100:
            raise ValueError("Weights must add up to 100")
        return self


class ScoringRules(BaseModel):
    weights: ScoreWeights = Field(default_factory=ScoreWeights)
    certified_min_score: float = Field(80, ge=0, le=100)
    conditional_min_score: float = Field(60, ge=0, le=100)
    severity_penalties: Dict[str, float] = Field(
        default_factory=lambda: {"critical": 10, "major": 5, "minor": 2}
    )

    @model_validator(mode="after")
    def check_thresholds(self):
        if self.conditional_min_score > self.certified_min_score:
            raise ValueError("conditional_min_score cannot be above certified_min_score")
        return self


# ─── Output ───
class CriterionScore(BaseModel):
    """Result for one pollutant. Used later to fill criterion_result."""
    code: str
    limit: float
    unit: str
    declared_value: Optional[float] = None
    sensor_value: Optional[float] = None
    retained_value: Optional[float] = None
    compliance_status: Literal["COMPLIANT", "NON_COMPLIANT", "UNDETERMINED"]
    points: float
    max_points: float
    is_blocking: bool
    # True when the value is usable but a human should check it
    # (Agent 2 flag, or a sensor value that is only indicative)
    needs_review: bool = False
    justification: str


class ScoreBreakdown(BaseModel):
    pollutants: float
    coherence: float
    permit: float
    additional: float
    inspection: float
    history: float


class ScoringResult(BaseModel):
    overall_score: float = Field(..., ge=0, le=100)
    score_breakdown: ScoreBreakdown
    compliant: List[str] = Field(default_factory=list)
    non_compliant: List[str] = Field(default_factory=list)
    needs_review: List[str] = Field(default_factory=list)
    decision: Literal["Certified", "Conditional", "Rejected"]
    # Value for analysis.recommendation (enum Recommendation)
    recommendation: Literal["FAVORABLE", "CONDITIONAL", "UNFAVORABLE"]
    blocking_criteria: List[str] = Field(default_factory=list)
    criteria_results: List[CriterionScore] = Field(default_factory=list)
