"""Contrat de sortie de l'agent 2 (Emission Report) -- partagé avec les agents 3 et 4.

Suit la documentation d'équipe (agents_doc.md) :
  * clés de polluants EXACTES : NOx, SO2, PM (puis CO2 et les additionnels de l'agent 1 : HCl, HF, TOC...)
  * valeur manquante = null (jamais 0) + needs_review = true
  * valeurs et unités TELLES QUE DÉCLARÉES (pas de conversion) ; mg/Nm3 par défaut si aucune unité n'est écrite
  * source citée : source_document + source_page
Champs en plus de la doc (facultatifs, ignorés si inutiles) : category, aggregation, reported_limit,
source_text, confidence.
"""
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

MAIN_POLLUTANTS = ("NOx", "SO2", "PM")


class Period(BaseModel):
    start: date | None = None
    end: date | None = None


class Emission(BaseModel):
    pollutant: str                                   # code normalisé : NOx, SO2, PM, CO2, HCl...
    category: Literal["main", "additional"] = "main"  # main = NOx/SO2/PM/CO2
    value: float | None                              # null si le polluant est absent du rapport (jamais 0)
    unit: str | None = None                          # ex. "mg/Nm3"
    period: str | None = None                        # année de reporting, ex. "2024" (format de la doc d'équipe)
    aggregation: Literal["annual_mean", "annual_total", "max", "unknown"] = "unknown"
    reported_limit: float | None = None              # seuil écrit DANS le rapport de l'usine (info, non fiable)
    source_document: str = "emission_report"
    source_page: int | None = None
    source_text: str | None = None                   # ligne d'origine : preuve du chiffre
    confidence: float = Field(1.0, ge=0, le=1)
    needs_review: bool = False                       # true : valeur absente ou unité supposée


class OtherValue(BaseModel):
    """Ligne chiffrée de la table des émissions qui n'est pas un polluant connu."""
    name: str
    value: float
    unit: str | None = None
    source_page: int | None = None
    source_text: str | None = None


class EmissionReport(BaseModel):
    schema_version: str = "1.0"
    status: Literal["OK", "PARTIAL", "FAILED"] = "OK"
    factory_id: int | None = None                    # fourni par l'orchestrateur (demande -> usine)
    factory_name: str | None = None
    reporting_period: Period | None = None
    emissions: list[Emission] = []
    other_values: list[OtherValue] = []
    warnings: list[str] = []

    def by_pollutant(self) -> dict[str, Emission]:
        """Accès direct : report.by_pollutant()["NOx"].value"""
        return {e.pollutant: e for e in self.emissions}

    def values(self) -> dict[str, float | None]:
        """{"NOx": 450.0, "SO2": 280.0, "PM": None} : pratique pour les agents 3 et 4."""
        return {e.pollutant: e.value for e in self.emissions}


class SensorStat(BaseModel):
    """Statistiques d'une colonne du journal des capteurs (CSV)."""
    name: str                                # NOx, SO2, PM ou autre colonne (temperature, flow_rate...)
    count: int                               # nombre de valeurs numériques valides
    missing: int = 0                         # cellules vides / illisibles (ignorées, jamais remplacées par 0)
    mean: float | None = None
    min: float | None = None
    max: float | None = None


class SensorSummary(BaseModel):
    schema_version: str = "1.0"
    status: Literal["OK", "PARTIAL", "FAILED"] = "OK"
    source_document: str = "sensor_logs"
    rows: int = 0
    period: Period | None = None
    pollutants: list[SensorStat] = []        # NOx, SO2, PM (moyenne annuelle = mean)
    other_columns: list[SensorStat] = []
    warnings: list[str] = []
