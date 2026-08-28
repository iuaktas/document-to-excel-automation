import re
from dataclasses import dataclass, asdict
from typing import Optional

@dataclass
class ExtractedData:
    product: Optional[str] = None
    manufacturer: Optional[str] = None
    temperature_min: Optional[float] = None
    temperature_max: Optional[float] = None
    pressure_operating: Optional[float] = None
    pressure_design: Optional[float] = None
    flow_rate: Optional[float] = None

    def to_dict(self):
        return asdict(self)

def _first(pattern: str, text: str):
    m = re.search(pattern, text, flags=re.IGNORECASE)
    return m.group(1).strip() if m else None

def _number(pattern: str, text: str):
    value = _first(pattern, text)
    return float(value.replace(",", ".")) if value else None

def parse_vendor_text(text: str) -> ExtractedData:
    return ExtractedData(
        product=_first(r"Product\s*:\s*(.+)", text),
        manufacturer=_first(r"Manufacturer\s*:\s*(.+)", text),
        temperature_min=_number(r"Minimum\s+Temperature\s*:\s*(-?\d+(?:[.,]\d+)?)", text),
        temperature_max=_number(r"Maximum\s+Temperature\s*:\s*(-?\d+(?:[.,]\d+)?)", text),
        pressure_operating=_number(r"Operating\s+Pressure\s*:\s*(-?\d+(?:[.,]\d+)?)", text),
        pressure_design=_number(r"Design\s+Pressure\s*:\s*(-?\d+(?:[.,]\d+)?)", text),
        flow_rate=_number(r"Flow\s+Rate\s*:\s*(-?\d+(?:[.,]\d+)?)", text),
    )
