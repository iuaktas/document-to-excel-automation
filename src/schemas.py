from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Optional


@dataclass
class FieldEvidence:
    value: Optional[float | str]
    unit: Optional[str] = None
    source_text: Optional[str] = None
    page: Optional[int] = None
    confidence: float = 0.0
    review_status: str = "review"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class CanonicalDocument:
    product: Optional[FieldEvidence] = None
    manufacturer: Optional[FieldEvidence] = None
    temperature_min: Optional[FieldEvidence] = None
    temperature_max: Optional[FieldEvidence] = None
    temperature_operating: Optional[FieldEvidence] = None
    temperature_design: Optional[FieldEvidence] = None
    pressure_operating: Optional[FieldEvidence] = None
    pressure_design: Optional[FieldEvidence] = None
    flow_rate: Optional[FieldEvidence] = None

    def to_dict(self) -> dict:
        result = {}
        for key, value in asdict(self).items():
            result[key] = value
        return result

    def flat_values(self) -> dict:
        """Backward-compatible values for the existing Excel layer."""
        result = {}
        for field_name, evidence in self.__dict__.items():
            result[field_name] = evidence.value if evidence else None
        return result
