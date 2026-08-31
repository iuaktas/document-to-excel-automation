from pathlib import Path

import pytest

from src.parser import parse_vendor_text


BASE = Path(__file__).resolve().parents[1] / "examples" / "variants"


@pytest.mark.parametrize(
    "filename, expected",
    [
        ("variant_01.txt", {"temperature_min": 12, "temperature_max": 85, "pressure_operating": 4.5, "pressure_design": 7.0, "flow_rate": 120}),
        ("variant_02.txt", {"temperature_min": 12, "temperature_max": 85, "pressure_operating": 4.5, "pressure_design": 7.0, "flow_rate": 120}),
        ("variant_03.txt", {"temperature_min": -10, "temperature_max": 120, "pressure_operating": 5.0, "pressure_design": 8.0, "flow_rate": 60}),
        ("variant_04.txt", {"temperature_min": 0, "temperature_max": 100, "pressure_operating": 4.999, "pressure_design": 7.998, "flow_rate": 90}),
        ("variant_05.txt", {"temperature_min": -20, "temperature_max": 95, "pressure_operating": 5.5, "pressure_design": 8.5, "flow_rate": 140}),
        ("variant_06.txt", {"temperature_min": 5, "temperature_max": 70, "pressure_operating": 3.2, "pressure_design": 6.4, "flow_rate": 150}),
        ("variant_07.txt", {"temperature_min": 10, "temperature_max": 80, "pressure_operating": 4, "pressure_design": 6, "flow_rate": 100}),
        ("variant_08.txt", {"temperature_min": 0, "temperature_max": 60, "pressure_operating": 3, "pressure_design": 5, "flow_rate": 54}),
        ("variant_09.txt", {"temperature_min": 4, "temperature_max": 55, "pressure_operating": 2.5, "pressure_design": 4, "flow_rate": 40}),
        ("variant_10.txt", {"temperature_min": 20, "temperature_max": 150, "pressure_operating": 49.99, "pressure_design": 60, "flow_rate": 20}),
    ],
)
def test_variant_extraction(filename, expected):
    text = (BASE / filename).read_text(encoding="utf-8")
    result = parse_vendor_text(text)
    data = result.to_dict()

    for key, expected_value in expected.items():
        assert data[key] == pytest.approx(expected_value, rel=2e-3, abs=2e-3)

    assert result.evidence
    for evidence in result.evidence.values():
        assert evidence.source_text
        assert evidence.line_number > 0
        assert 0 <= evidence.confidence <= 1


def test_missing_unit_requires_review():
    text = (BASE / "variant_07.txt").read_text(encoding="utf-8")
    result = parse_vendor_text(text)
    assert result.evidence["temperature_min"].review_status == "review"
    assert result.evidence["temperature_max"].review_status == "review"
