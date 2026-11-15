"""Pydantic schema for Agent 1 output - validates LLM JSON response."""
from typing import Optional, List, Dict
from pydantic import BaseModel, Field, field_validator


class StandardCriteria(BaseModel):
    """Structured output of Agent 1 - Standard Criteria Agent."""
    standard_name: str = Field(..., description="Official standard name")
    sector: str = Field(..., description="Industrial sector")
    pollutants: Dict[str, Optional[float]] = Field(
        ...,
        description="Main pollutants with thresholds in mg/Nm3 (keys: NOx, SO2, PM)"
    )
    permit_required: bool = Field(True, description="Environmental permit required")
    inspection_required: bool = Field(True, description="Inspection report required")
    additional_pollutants: Dict[str, Optional[float]] = Field(
        default_factory=dict,
        description="Additional pollutants (HCl, HF, TOC) in mg/Nm3"
    )
    additional_requirements: List[str] = Field(
        default_factory=list,
        description="Other requirements (ISO 14001, annual report, etc.)"
    )

    @field_validator("permit_required", "inspection_required", mode="before")
    @classmethod
    def replace_null_boolean(cls, value):
        """Use the declared default when the model explicitly returns null."""
        return True if value is None else value

    @field_validator("pollutants")
    @classmethod
    def validate_main_pollutants(cls, v):
        required_keys = {"NOx", "SO2", "PM"}
        if not required_keys.issubset(v.keys()):
            missing = required_keys - v.keys()
            raise ValueError(f"Missing required pollutant keys: {missing}")
        return v

    def to_db_format(self) -> dict:
        """Convert to the format stored in StandardVersion.extracted_criteria."""
        return {
            "standard_name": self.standard_name,
            "sector": self.sector,
            "pollutants": self.pollutants,
            "permit_required": self.permit_required,
            "inspection_required": self.inspection_required,
            "additional_pollutants": self.additional_pollutants,
            "additional_requirements": self.additional_requirements,
        }