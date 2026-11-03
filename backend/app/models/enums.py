# Le fichier enums.py définit les valeurs autorisées pour les rôles et les statuts. 
# Par exemple, un utilisateur pourra être ADMIN ou USINE.

from enum import Enum


class UserRole(str, Enum):
    ADMIN = "ADMIN"
    USINE = "USINE"


class StandardStatus(str, Enum):
    BROUILLON = "BROUILLON"
    PUBLIE = "PUBLIE"
    CLOTURE = "CLOTURE"


class ApplicationStatus(str, Enum):
    EN_ATTENTE = "EN_ATTENTE"
    EN_COURS = "EN_COURS"
    ANALYSE_TERMINEE = "ANALYSE_TERMINEE"
    ERREUR = "ERREUR"


class AnalysisStatus(str, Enum):
    EN_ATTENTE = "EN_ATTENTE"
    EN_COURS = "EN_COURS"
    TERMINEE = "TERMINEE"
    ERREUR = "ERREUR"


class AgentStatus(str, Enum):
    EN_ATTENTE = "EN_ATTENTE"
    EN_COURS = "EN_COURS"
    TERMINE = "TERMINE"
    ERREUR = "ERREUR"


class AgentCode(str, Enum):
    EMISSION = "EMISSION"
    VERIFICATION = "VERIFICATION"
    SCORING = "SCORING"
    REPORT = "REPORT"


class DocumentType(str, Enum):
    EMISSION = "EMISSION"
    PERMIS = "PERMIS"
    CAPTEURS = "CAPTEURS"
    INSPECTION = "INSPECTION"


class ComplianceStatus(str, Enum):
    CONFORME = "CONFORME"
    NON_CONFORME = "NON_CONFORME"
    INDETERMINE = "INDETERMINE"


class Recommendation(str, Enum):
    FAVORABLE = "FAVORABLE"
    CONDITIONNELLE = "CONDITIONNELLE"
    DEFAVORABLE = "DEFAVORABLE"


class DecisionStatus(str, Enum):
    ACCORDEE = "ACCORDEE"
    CONDITIONNELLE = "CONDITIONNELLE"
    REFUSEE = "REFUSEE"