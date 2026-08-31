from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class NormalizedValue:
    value: float
    unit: Optional[str]
    normalized_value: float
    normalized_unit: Optional[str]
    converted: bool


def _clean_unit(unit: Optional[str]) -> Optional[str]:
    if unit is None:
        return None
    cleaned = unit.strip().lower().replace("°", "")
    aliases = {
        "c": "C",
        "degc": "C",
        "celsius": "C",
        "f": "F",
        "degf": "F",
        "fahrenheit": "F",
        "bar": "bar",
        "kpa": "kPa",
        "mpa": "MPa",
        "psi": "psi",
        "m3/h": "m3/h",
        "m³/h": "m3/h",
        "m3/hr": "m3/h",
        "l/min": "L/min",
        "lpm": "L/min",
    }
    return aliases.get(cleaned, unit.strip())


def normalize(field_name: str, value: float, unit: Optional[str]) -> NormalizedValue:
    u = _clean_unit(unit)

    if field_name.startswith("temperature_"):
        if u == "F":
            c = (value - 32.0) * 5.0 / 9.0
            return NormalizedValue(value, u, round(c, 4), "C", True)
        return NormalizedValue(value, u, value, "C" if u == "C" else u, False)

    if field_name.startswith("pressure_"):
        if u == "kPa":
            return NormalizedValue(value, u, round(value / 100.0, 6), "bar", True)
        if u == "MPa":
            return NormalizedValue(value, u, round(value * 10.0, 6), "bar", True)
        if u == "psi":
            return NormalizedValue(value, u, round(value * 0.0689475729, 6), "bar", True)
        return NormalizedValue(value, u, value, "bar" if u == "bar" else u, False)

    if field_name == "flow_rate":
        if u == "L/min":
            # 1 L/min = 0.06 m3/h
            return NormalizedValue(value, u, round(value * 0.06, 6), "m3/h", True)
        return NormalizedValue(value, u, value, "m3/h" if u == "m3/h" else u, False)

    return NormalizedValue(value, u, value, u, False)
