"""Pydantic schemas for Agent 4 - Scoring Agent.

Inputs: the outputs of Agent 2 (emissions) and Agent 3 (verification), and the
scoring rules of the standard version. The limits come from Agent 1
(StandardCriteria, in agent_1_schema.py).

The Agent 2 and Agent 3 formats follow agents_doc.md. They are not final yet:
update them here when Rim and the Agent 3 owner commit their own schemas.
"""
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field, model_validator

MAIN_POLLUTANTS = ("NOx", "SO2", "PM")
ADDITIONAL_POLLUTANTS = ("HCl", "HF", "TOC")


# ─── Input: Agent 2 (emissions declared by the factory) ───
class EmissionValue(BaseModel):
    pollutant: str
    value: Optional[float] = None  # null = not declared, never 0
    unit: Optional[str] = None
    period: Optional[str] = None
    source_document: Optional[str] = None
    source_page: Optional[int] = None


class EmissionsInput(BaseModel):
    factory_id: Optional[int] = None
    emissions: List[EmissionValue] = Field(default_factory=list)


# ─── Input: Agent 3 (document checks) ───
class DocumentCheck(BaseModel):
    type: str  # "permit", "inspection_report", ...
    status: str  # permit: valid | expired | missing ; inspection: compliant | non_compliant | missing
    expiry_date: Optional[str] = None
    source_key: Optional[str] = None
    violations: List[str] = Field(default_factory=list)


class Inconsistency(BaseModel):
    type: str
    pollutant: Optional[str] = None
    declared: Optional[float] = None
    measured: Optional[float] = None
    severity: Literal["critical", "major", "minor"]


class VerificationInput(BaseModel):
    documents: List[DocumentCheck] = Field(default_factory=list)
    inconsistencies: List[Inconsistency] = Field(default_factory=list)
    documentary_status: Optional[str] = None
    # Sensor value per pollutant (asked from Agent 3, not in agents_doc.md yet)
    sensor_values: Dict[str, Optional[float]] = Field(default_factory=dict)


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
