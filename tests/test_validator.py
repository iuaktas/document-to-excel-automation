from src.validator import validate


def test_valid_data_has_no_findings():
    data = {
        "product": "Industrial Pump A12",
        "manufacturer": "ABC Engineering",
        "temperature_min": 12,
        "temperature_max": 85,
        "pressure_operating": 4.5,
        "pressure_design": 7.0,
    }
    assert validate(data) == []


def test_invalid_temperature_is_flagged():
    data = {
        "product": "Industrial Pump A12",
        "manufacturer": "ABC Engineering",
        "temperature_min": 90,
        "temperature_max": 20,
    }
    findings = validate(data)
    assert any(item["field"] == "temperature" for item in findings)
