"""Allowed roles, document types and workflow statuses."""
from enum import Enum


class UserRole(str, Enum):
    ADMIN = "ADMIN"
    FACTORY = "FACTORY"


class StandardStatus(str, Enum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    CLOSED = "CLOSED"


class ApplicationStatus(str, Enum):
    DRAFT = "DRAFT"
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    ANALYSIS_COMPLETED = "ANALYSIS_COMPLETED"
    ERROR = "ERROR"
    NEEDS_REVISION = "NEEDS_REVISION"
    CANCELLED = "CANCELLED"
    WITHDRAWN = "WITHDRAWN"
    REJECTED = "REJECTED"
    CERTIFIED = "CERTIFIED"
    CONDITIONALLY_CERTIFIED = "CONDITIONALLY_CERTIFIED"

class AnalysisStatus(str, Enum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    ERROR = "ERROR"


class AgentStatus(str, Enum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    ERROR = "ERROR"


class AgentCode(str, Enum):
    EMISSION = "EMISSION"
    VERIFICATION = "VERIFICATION"
    SCORING = "SCORING"
    REPORT = "REPORT"


class DocumentType(str, Enum):
    EMISSION = "EMISSION"
    PERMIT = "PERMIT"
    SENSORS = "SENSORS"
    INSPECTION = "INSPECTION"


class ComplianceStatus(str, Enum):
    COMPLIANT = "COMPLIANT"
    NON_COMPLIANT = "NON_COMPLIANT"
    UNDETERMINED = "UNDETERMINED"


class Recommendation(str, Enum):
    FAVORABLE = "FAVORABLE"
    CONDITIONAL = "CONDITIONAL"
    UNFAVORABLE = "UNFAVORABLE"


class DecisionStatus(str, Enum):
    GRANTED = "GRANTED"
    CONDITIONAL = "CONDITIONAL"
    REJECTED = "REJECTED"
    CORRECTIONS_REQUESTED = "CORRECTIONS_REQUESTED"