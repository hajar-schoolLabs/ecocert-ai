"""response models of the factory test API.

These classes are the security filter: a field that is not declared here cannot
reach the browser. Left out on purpose: report, error_message, declared_value,
sensor_value, retained_value, evidence, justification of criterion results,
agent output_json, storage_key and extracted_criteria.
"""
from datetime import date, datetime
from typing import Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import (
    AgentCode,
    AgentStatus,
    AnalysisStatus,
    ApplicationStatus,
    ComplianceStatus,
    DecisionStatus,
    DocumentType,
    Recommendation,
    StandardStatus,
)


# ─── Published standards ───
class CriterionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    label: str
    operator: str
    threshold_value: float
    unit: str
    comparison_basis: str
    # weight: float
    # is_blocking: bool
    # Both are optional since migration 62f4d0b38c12: a criterion without weight
    # made the whole list of published standards fail (500).
    weight: Optional[float] = None
    is_blocking: Optional[bool] = None


class RequiredDocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    document_type: DocumentType
    is_required: bool


class StandardSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    sector: str
    description: Optional[str] = None


class StandardVersionDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    standard_id: int
    version_number: int
    status: StandardStatus
    published_at: Optional[datetime] = None
    standard: StandardSummary
    criteria: List[CriterionRead]
    required_documents: List[RequiredDocumentRead]


# ─── Applications ───
class ApplicationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    standard_version_id: int = Field(..., ge=1)


class ApplicationUpdate(BaseModel):
    """Edit before the analysis: today only the standard version can change."""
    model_config = ConfigDict(extra="forbid")

    standard_version_id: int = Field(..., ge=1)


class ReasonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Optional[str] = Field(None, max_length=500)


class ApplicationRead(BaseModel):
    id: int
    factory_id: int
    standard_version_id: int
    status: ApplicationStatus
    created_at: datetime
    submitted_at: Optional[datetime] = None
    updated_at: datetime
    has_analysis: bool


class ApplicationSummary(ApplicationRead):
    """One row of the "my requests" list."""
    standard_name: str
    version_number: int


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    application_id: int
    document_type: DocumentType
    original_filename: str
    mime_type: str
    size_bytes: int
    uploaded_at: datetime


class ApplicationDetail(ApplicationRead):
    standard_version: StandardVersionDetail
    documents: List[DocumentRead]


# ─── Progress and results ───
class AgentProgress(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    agent_code: AgentCode
    status: AgentStatus


class ProgressRead(BaseModel):
    application_status: ApplicationStatus
    attempt_number: Optional[int] = None
    analysis_status: Optional[AnalysisStatus] = None
    agents: List[AgentProgress]


class CriterionResultRead(BaseModel):
    # """Compliant or not, per criterion. No measured value, no evidence."""
    """Compliant or not, per criterion, with the value used by the score.

    retained_value is the factory's own declared value (Agent 4 keeps the sensor
    reading as indicative only). Sensor readings and evidence stay admin-only.
    The results page needed it: its chart and its "Value" column were empty.
    """
    criterion_id: int
    code: str
    label: str
    operator: str
    threshold_value: float
    unit: str
    # is_blocking: bool
    is_blocking: Optional[bool] = None  # optional since migration 62f4d0b38c12
    compliance_status: ComplianceStatus
    retained_value: Optional[float] = None


class DecisionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    decision: DecisionStatus
    justification: str
    decided_at: datetime
    valid_until: Optional[date] = None


class ResultRead(BaseModel):
    application_id: int
    analysis_id: int
    finished_at: Optional[datetime] = None
    global_score: Optional[float] = None
    recommendation: Optional[Recommendation] = None
    compliant_count: int
    non_compliant_count: int
    criteria: List[CriterionResultRead]
    decision: Optional[DecisionRead] = None
    # Points of each part of the score (Agent 4): pollutants, coherence, permit...
    score_breakdown: Dict[str, float] = {}


# ─── History ───
class HistoryEntry(BaseModel):
    """One row of application_status_history, as the factory sees it.

    changed_by is replaced by by_you: the factory never learns which admin acted.
    """
    from_status: Optional[ApplicationStatus] = None
    to_status: ApplicationStatus
    changed_at: datetime
    reason: str
    by_you: bool
