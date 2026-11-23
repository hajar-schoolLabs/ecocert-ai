from app.models.user import User
from app.models.factory import Factory
from app.models.standard import Standard
from app.models.standard_version import StandardVersion
from app.models.criterion import Criterion
from app.models.required_document import RequiredDocument
from app.models.application import Application
from app.models.document import Document
from app.models.analysis import Analysis
from app.models.agent_execution import AgentExecution
from app.models.criterion_result import CriterionResult
from app.models.decision import Decision
from app.models.analysis_document import AnalysisDocument
from app.models.application_status_history import ApplicationStatusHistory

# These imports load every model, so SQLAlchemy and Alembic know all the tables.
# __all__ says they are exported on purpose (ruff reported them as unused).
__all__ = [
    "User", "Factory", "Standard", "StandardVersion", "Criterion", "RequiredDocument",
    "Application", "Document", "Analysis", "AgentExecution", "CriterionResult",
    "Decision", "AnalysisDocument", "ApplicationStatusHistory",
]
