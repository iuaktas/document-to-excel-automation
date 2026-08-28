from src.parser import parse_vendor_text


def test_parse_vendor_text():
    text = """
    Product: Industrial Pump A12
    Manufacturer: ABC Engineering
    Minimum Temperature: 12 C
    Maximum Temperature: 85 C
    Operating Pressure: 4.5 bar
    Design Pressure: 7.0 bar
    Flow Rate: 120 m3/h
    """
    data = parse_vendor_text(text).to_dict()

    assert data["product"] == "Industrial Pump A12"
    assert data["manufacturer"] == "ABC Engineering"
    assert data["temperature_min"] == 12.0
    assert data["temperature_max"] == 85.0
    assert data["pressure_operating"] == 4.5
    assert data["pressure_design"] == 7.0
    assert data["flow_rate"] == 120.0
