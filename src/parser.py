from __future__ import annotations

import re
from dataclasses import dataclass, asdict, field
from typing import Optional

from src.unit_normalizer import normalize


@dataclass
class FieldEvidence:
    field: str
    raw_value: object
    normalized_value: object
    unit: Optional[str]
    normalized_unit: Optional[str]
    source_text: str
    line_number: int
    confidence: float
    review_status: str
    matched_label: str
    extractor: str = "rule-based-v2"


@dataclass
class ExtractedData:
    product: Optional[str] = None
    manufacturer: Optional[str] = None
    temperature_min: Optional[float] = None
    temperature_max: Optional[float] = None
    pressure_operating: Optional[float] = None
    pressure_design: Optional[float] = None
    flow_rate: Optional[float] = None
    evidence: dict[str, FieldEvidence] = field(default_factory=dict)

    def to_dict(self):
        """Backward-compatible flat values used by Excel writer and existing tests."""
        result = asdict(self)
        result.pop("evidence", None)
        return result

    def to_structured_dict(self):
        return {
            "values": self.to_dict(),
            "evidence": {name: asdict(item) for name, item in self.evidence.items()},
            "review_required": [
                name for name, item in self.evidence.items()
                if item.review_status == "review"
            ],
        }


FIELD_PATTERNS: dict[str, list[tuple[str, float]]] = {
    "temperature_min": [
        (r"minimum\s+(?:operating\s+)?temperature", 0.99),
        (r"min\.?\s+(?:operating\s+)?temp(?:erature)?", 0.96),
        (r"lower\s+temperature\s+limit", 0.94),
        (r"lower\s+allowable\s+temperature", 0.92),
        (r"temperature\s*[-/]?\s*min(?:imum)?", 0.93),
    ],
    "temperature_max": [
        (r"maximum\s+(?:operating\s+)?temperature", 0.99),
        (r"max\.?\s+(?:operating\s+)?temp(?:erature)?", 0.96),
        (r"upper\s+temperature\s+limit", 0.94),
        (r"upper\s+allowable\s+temperature", 0.92),
        (r"temperature\s*[-/]?\s*max(?:imum)?", 0.93),
    ],
    "pressure_operating": [
        (r"operating\s+pressure", 0.99),
        (r"working\s+pressure", 0.96),
        (r"normal\s+operating\s+pressure", 0.97),
        (r"pressure\s*[-/]?\s*operating", 0.93),
    ],
    "pressure_design": [
        (r"design\s+pressure", 0.99),
        (r"rated\s+pressure", 0.94),
        (r"maximum\s+allowable\s+working\s+pressure", 0.95),
        (r"mawp", 0.92),
        (r"pressure\s*[-/]?\s*design", 0.93),
    ],
    "flow_rate": [
        (r"flow\s+rate", 0.99),
        (r"rated\s+flow", 0.95),
        (r"nominal\s+flow", 0.94),
        (r"capacity", 0.88),
    ],
}

META_PATTERNS: dict[str, list[tuple[str, float]]] = {
    "product": [
        (r"product", 0.99),
        (r"equipment", 0.94),
        (r"model", 0.90),
    ],
    "manufacturer": [
        (r"manufacturer", 0.99),
        (r"vendor", 0.94),
        (r"supplier", 0.92),
        (r"make", 0.90),
    ],
}

NUMBER_UNIT_RE = re.compile(
    r"(?P<value>[+-]?\d+(?:[.,]\d+)?)\s*"
    r"(?P<unit>°?\s*(?:C|F)|degC|degF|Celsius|Fahrenheit|bar|kPa|MPa|psi|m3/h|m³/h|m3/hr|L/min|lpm)?",
    flags=re.IGNORECASE,
)


def _review_status(confidence: float, unit: Optional[str], field_name: str) -> str:
    if confidence < 0.90:
        return "review"
    if field_name not in {"product", "manufacturer"} and not unit:
        return "review"
    return "accepted"


def _extract_meta(lines: list[str], result: ExtractedData) -> None:
    for line_number, raw_line in enumerate(lines, start=1):
        line = raw_line.strip()
        if not line:
            continue
        for field_name, patterns in META_PATTERNS.items():
            if getattr(result, field_name) is not None:
                continue
            for pattern, confidence in patterns:
                m = re.match(rf"^\s*(?P<label>{pattern})\s*[:=\-]\s*(?P<value>.+?)\s*$", line, re.I)
                if not m:
                    continue
                value = m.group("value").strip()
                setattr(result, field_name, value)
                result.evidence[field_name] = FieldEvidence(
                    field=field_name,
                    raw_value=value,
                    normalized_value=value,
                    unit=None,
                    normalized_unit=None,
                    source_text=line,
                    line_number=line_number,
                    confidence=confidence,
                    review_status=_review_status(confidence, None, field_name),
                    matched_label=m.group("label"),
                )
                break


def _extract_numeric(lines: list[str], result: ExtractedData) -> None:
    for line_number, raw_line in enumerate(lines, start=1):
        line = raw_line.strip()
        if not line:
            continue
        for field_name, patterns in FIELD_PATTERNS.items():
            if getattr(result, field_name) is not None:
                continue
            for pattern, base_confidence in patterns:
                label_match = re.search(pattern, line, re.I)
                if not label_match:
                    continue

                remainder = line[label_match.end():].strip()
                # Remove a label/value separator without swallowing a negative numeric sign.
                remainder = re.sub(r"^(?:[:=]\s*|[-–—]\s+)", "", remainder)
                value_match = NUMBER_UNIT_RE.search(remainder)
                if not value_match:
                    continue

                raw_value = float(value_match.group("value").replace(",", "."))
                raw_unit = value_match.group("unit")
                raw_unit = raw_unit.strip() if raw_unit else None
                normalized = normalize(field_name, raw_value, raw_unit)

                confidence = base_confidence
                if raw_unit is None:
                    confidence = min(confidence, 0.84)
                elif normalized.normalized_unit not in {"C", "bar", "m3/h"}:
                    confidence = min(confidence, 0.86)

                setattr(result, field_name, normalized.normalized_value)
                result.evidence[field_name] = FieldEvidence(
                    field=field_name,
                    raw_value=raw_value,
                    normalized_value=normalized.normalized_value,
                    unit=normalized.unit,
                    normalized_unit=normalized.normalized_unit,
                    source_text=line,
                    line_number=line_number,
                    confidence=round(confidence, 2),
                    review_status=_review_status(confidence, raw_unit, field_name),
                    matched_label=label_match.group(0),
                )
                break


def parse_vendor_text(text: str) -> ExtractedData:
    """
    V2 foundation parser.

    It remains deterministic, but it now supports multiple label variants,
    unit normalization, source evidence, confidence and review status.
    The same output contract can later be populated by an LLM extractor.
    """
    lines = text.splitlines()
    result = ExtractedData()
    _extract_meta(lines, result)
    _extract_numeric(lines, result)
    return result
