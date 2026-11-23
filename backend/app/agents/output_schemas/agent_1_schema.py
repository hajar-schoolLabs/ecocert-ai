"""Pydantic schema for Agent 1 output - validates LLM JSON response."""
import re
from typing import Optional, List, Dict
# from pydantic import BaseModel, Field, field_validator
from pydantic import BaseModel, Field, field_validator, model_validator

MAIN_POLLUTANTS = ("NOx", "SO2", "PM")
ADDITIONAL_POLLUTANTS = ("HCl", "HF", "TOC")
# Names the LLM writes for each pollutant (lower case, no spaces)
POLLUTANT_ALIASES = {
    "nox": "NOx", "no2": "NOx", "no_x": "NOx", "nitrogenoxides": "NOx", "oxidesofnitrogen": "NOx",
    "so2": "SO2", "sox": "SO2", "sulfurdioxide": "SO2", "sulphurdioxide": "SO2",
    "pm": "PM", "dust": "PM", "particulates": "PM", "particulatematter": "PM", "pm10": "PM",
    "hcl": "HCl", "hydrogenchloride": "HCl",
    "hf": "HF", "hydrogenfluoride": "HF",
    "toc": "TOC", "totalorganiccarbon": "TOC",
}
NUMBER = re.compile(r"-?\d+(?:[.,]\d+)?")


def _pollutant_code(key: str) -> str:
    return POLLUTANT_ALIASES.get(re.sub(r"[\s\-_()]", "", str(key)).lower(), str(key))


def _limit_value(value):
    """'450 mg/Nm3' -> 450.0, '50,5' -> 50.5, 'null' / '' / None -> None."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    match = NUMBER.search(str(value))
    return float(match.group().replace(",", ".")) if match else None


def _clean_pollutants(values) -> dict:
    if not isinstance(values, dict):
        return values
    return {_pollutant_code(key): _limit_value(value) for key, value in values.items()}


class StandardCriteria(BaseModel):
    """Structured output of Agent 1 - Standard Criteria Agent."""
    standard_name: str = Field(..., description="Official standard name")
    sector: str = Field(..., description="Industrial sector")
    pollutants: Dict[str, Optional[float]] = Field(
        ...,
        description="Main pollutants with thresholds in mg/Nm3 (keys: NOx, SO2, PM)"
    )
    # permit_required: bool = Field(True, description="Environmental permit required")
    # inspection_required: bool = Field(True, description="Inspection report required")
    # null = the standard does not say (kept unknown, not replaced by True)
    permit_required: Optional[bool] = Field(True, description="Environmental permit required")
    inspection_required: Optional[bool] = Field(True, description="Inspection report required")
    additional_pollutants: Dict[str, Optional[float]] = Field(
        default_factory=dict,
        description="Additional pollutants (HCl, HF, TOC) in mg/Nm3"
    )
    additional_requirements: List[str] = Field(
        default_factory=list,
        description="Other requirements (ISO 14001, annual report, etc.)"
    )

    @model_validator(mode="before")
    @classmethod
    def unwrap_source(cls, data):
        """mistral sometimes answers {"source": {"name", "sector", "emission_control"}}."""
        if isinstance(data, dict) and isinstance(data.get("source"), dict):
            source = data["source"]
            data = {key: value for key, value in data.items() if key != "source"}
            data.setdefault("standard_name", source.get("name") or source.get("standard_name"))
            data.setdefault("sector", source.get("sector"))
            data.setdefault(
                "pollutants",
                source.get("emission_control") or source.get("pollutants") or {},
            )
        return data

    # @field_validator("permit_required", "inspection_required", mode="before")
    # @classmethod
    # def replace_null_boolean(cls, value):
    #     """Use the declared default when the model explicitly returns null."""
    #     return True if value is None else value
    # null is now kept: Agent 4 and the publish step decide what an unknown flag means.

    @field_validator("pollutants", "additional_pollutants", mode="before")
    @classmethod
    def normalize_pollutants(cls, v):
        """Keys nox / dust / hcl -> NOx / PM / HCl, values '450 mg/Nm3' -> 450.0."""
        return _clean_pollutants(v)

    @field_validator("pollutants")
    @classmethod
    def validate_main_pollutants(cls, v):
        # required_keys = {"NOx", "SO2", "PM"}
        # if not required_keys.issubset(v.keys()):
        #     missing = required_keys - v.keys()
        #     raise ValueError(f"Missing required pollutant keys: {missing}")
        # return v
        # A standard may not limit every main pollutant: a missing one is None
        # (no limit found) instead of making the whole extraction fail.
        return {**{code: None for code in MAIN_POLLUTANTS}, **v}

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
