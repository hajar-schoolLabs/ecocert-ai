"""Isolated validation models for the Agent 2 output consumed by Agent 3."""

from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Agent2ContractModel(BaseModel):
    """Allow additive Agent 2 fields until its shared schema is available."""

    model_config = ConfigDict(extra="allow")


class ReportingPeriod(Agent2ContractModel):
    start: date | None = None
    end: date | None = None

    @field_validator("start", "end", mode="before")
    @classmethod
    def treat_invalid_dates_as_missing(cls, value: Any) -> date | None:
        if value is None or isinstance(value, date):
            return value
        if not isinstance(value, str):
            return None
        try:
            return date.fromisoformat(value)
        except ValueError:
            return None


class Agent2Emission(Agent2ContractModel):
    pollutant: str | None = Field(default=None, min_length=1)
    category: str | None = None
    value: float | None = Field(default=None, allow_inf_nan=False)
    unit: str | None = None
    period: str | None = None
    aggregation: str | None = None
    reported_limit: float | None = Field(default=None, allow_inf_nan=False)
    source_document: str | None = None
    source_page: int | None = Field(default=None, ge=1)
    source_text: str | None = None
    confidence: float | None = Field(default=None, allow_inf_nan=False)
    needs_review: bool | None = None


class Agent2Output(Agent2ContractModel):
    """Agent 2 emission report contract, kept independent of its implementation."""

    file: str = Field(min_length=1)
    kind: str = Field(min_length=1)
    schema_version: str = Field(min_length=1)
    status: str = Field(min_length=1)
    factory_id: int | None = Field(gt=0)
    factory_name: str | None = None
    reporting_period: ReportingPeriod | None = None
    emissions: list[Agent2Emission] | None = None
    other_values: list[Any] | None = None
    warnings: list[Any] | None = None
