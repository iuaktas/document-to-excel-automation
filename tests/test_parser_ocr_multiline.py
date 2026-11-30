from src.parser import parse_vendor_text


def test_parser_merges_ocr_split_label_value_lines():
    text = """VENDOR TECHNICAL DATASHEET
Product:
Industrial Pump A12
Manufacturer:
ABC Engineering
Minimum Temperature:
12 C
Maximum Temperature:
85 C
Operating Pressure:
4.5 bar
Design Pressure:
7.0 bar
Flow Rate:
120 m3/h
"""

    result = parse_vendor_text(text)

    assert result.to_dict() == {
        "product": "Industrial Pump A12",
        "manufacturer": "ABC Engineering",
        "temperature_min": 12.0,
        "temperature_max": 85.0,
        "pressure_operating": 4.5,
        "pressure_design": 7.0,
        "flow_rate": 120.0,
    }
    assert len(result.evidence) == 7
    assert result.evidence["pressure_operating"].source_text == "Operating Pressure: 4.5 bar"
    assert result.evidence["pressure_operating"].line_number == 10


def test_parser_does_not_merge_missing_field_into_next_label():
    text = """Minimum Temperature:
Maximum Temperature:
85 C
"""

    result = parse_vendor_text(text)

    assert result.temperature_min is None
    assert result.temperature_max == 85.0
    assert result.evidence["temperature_max"].line_number == 2
