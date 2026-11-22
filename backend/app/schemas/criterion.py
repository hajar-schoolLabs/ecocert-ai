from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class CriterionInput(BaseModel):
    code: str = Field(min_length=1, max_length=100)
    label: str = Field(min_length=1, max_length=200)
    operator: Literal["<", "<=", ">", ">=", "="]
    threshold_value: Decimal = Field(
        max_digits=18,
        decimal_places=6,
        allow_inf_nan=False,
    )
    unit: str = Field(min_length=1, max_length=50)
    comparison_basis: str = Field(min_length=1, max_length=150)
    weight: Decimal | None = Field(
        default=None,
        ge=0,
        le=100,
        max_digits=5,
        decimal_places=2,
        allow_inf_nan=False,
    )
    is_blocking: bool | None = None

    @field_validator("code", "label", "unit", "comparison_basis")
    @classmethod
    def reject_blank_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("This field cannot be blank.")
        return normalized


class CriterionReplacement(BaseModel):
    criteria: list[CriterionInput] = Field(min_length=1)

    @model_validator(mode="after")
    def require_unique_codes(self):
        codes = [criterion.code for criterion in self.criteria]
        if len(codes) != len(set(codes)):
            raise ValueError("Criterion codes must be unique within a version.")
        return self


class CriterionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    standard_version_id: int
    code: str
    label: str
    operator: str
    threshold_value: Decimal
    unit: str
    comparison_basis: str
    weight: Decimal | None
    is_blocking: bool | None
