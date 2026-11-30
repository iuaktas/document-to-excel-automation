from pathlib import Path
from copy import copy

from openpyxl import Workbook, load_workbook

from src.template_mapper import (
    analyze_template,
    fill_template_with_mapping,
    parse_target_reference,
)


def test_analyzer_handles_direct_label_customer_template(tmp_path: Path):
    template = tmp_path / "customer.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Pump Sheet"
    rows = [
        ("Vendor", None),
        ("Model", None),
        (None, None),
        ("Minimum Temperature", None),
        ("Maximum Temperature", None),
        ("Working Pressure", None),
        ("Design Pressure", None),
        ("Flow Rate", None),
    ]
    for row_number, (label, value) in enumerate(rows, start=1):
        ws.cell(row_number, 1).value = label
        ws.cell(row_number, 2).value = value
    wb.save(template)

    analysis = analyze_template(template)
    suggestions = analysis["suggestions"]

    assert suggestions["manufacturer"]["target"] == "'Pump Sheet'!B1"
    assert suggestions["product"]["target"] == "'Pump Sheet'!B2"
    assert suggestions["temperature_min"]["target"] == "'Pump Sheet'!B4"
    assert suggestions["temperature_max"]["target"] == "'Pump Sheet'!B5"
    assert suggestions["pressure_operating"]["target"] == "'Pump Sheet'!B6"
    assert suggestions["pressure_design"]["target"] == "'Pump Sheet'!B7"
    assert suggestions["flow_rate"]["target"] == "'Pump Sheet'!B8"


def test_fill_custom_template_preserves_unmapped_cells(tmp_path: Path):
    template = tmp_path / "template.xlsx"
    output = tmp_path / "output.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    ws["A1"] = "Product"
    ws["B1"] = None
    ws["D1"] = "Do not change"
    ws["D2"] = "=1+1"
    wb.save(template)

    fill_template_with_mapping(
        template,
        output,
        {"product": "Pump X"},
        {"product": "Data!B1"},
    )

    completed = load_workbook(output, data_only=False)
    completed_ws = completed["Data"]
    assert completed_ws["B1"].value == "Pump X"
    assert completed_ws["D1"].value == "Do not change"
    assert completed_ws["D2"].value == "=1+1"
    assert parse_target_reference("'Pump Sheet'!$B$7") == ("Pump Sheet", "B7")


def test_diagnostics_detect_starter_template_display_risks():
    from src.template_mapper import diagnose_template_mapping

    template = Path(__file__).resolve().parents[1] / "examples" / "template" / "engineering_template.xlsx"
    data = {
        "product": "Industrial Pump A12",
        "manufacturer": "ABC Engineering",
        "temperature_min": 12,
        "temperature_max": 85,
        "pressure_operating": 4.5,
        "pressure_design": 7,
        "flow_rate": 120,
    }
    mapping = {
        "product": "'Technical Data'!G2",
        "manufacturer": "'Technical Data'!G3",
        "temperature_min": "'Technical Data'!B2",
        "temperature_max": "'Technical Data'!C2",
        "pressure_operating": "'Technical Data'!B3",
        "pressure_design": "'Technical Data'!C3",
        "flow_rate": "'Technical Data'!B4",
    }

    diagnostics = diagnose_template_mapping(template, data, mapping)

    assert diagnostics["can_export"] is True
    assert diagnostics["error_count"] == 0
    assert diagnostics["warning_count"] >= 3
    assert diagnostics["safe_fix_count"] >= 3
    codes = {(item["field"], item["code"]) for item in diagnostics["issues"]}
    assert ("pressure_operating", "narrow_column") in codes
    assert ("flow_rate", "narrow_column") in codes
    assert ("product", "wrapped_text") in codes


def test_diagnostics_detect_integer_format_that_can_round_decimal(tmp_path: Path):
    from src.template_mapper import diagnose_template_mapping

    template = tmp_path / "integer-format.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    ws["A1"] = "Working Pressure"
    ws["B1"].number_format = "0"
    ws.column_dimensions["B"].width = 15
    wb.save(template)

    diagnostics = diagnose_template_mapping(
        template,
        {"pressure_operating": 4.5},
        {"pressure_operating": "Data!B1"},
    )

    codes = {item["code"] for item in diagnostics["issues"]}
    assert "decimal_display" in codes


def test_diagnostics_report_formula_and_non_anchor_merged_cells(tmp_path: Path):
    from src.template_mapper import diagnose_template_mapping

    template = tmp_path / "unsafe.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Input"
    ws["B1"] = "=1+1"
    ws.merge_cells("B2:C2")
    wb.save(template)

    diagnostics = diagnose_template_mapping(
        template,
        {"product": "Pump", "manufacturer": "Maker"},
        {"product": "Input!B1", "manufacturer": "Input!C2"},
    )

    codes = {(item["field"], item["code"]) for item in diagnostics["issues"]}
    assert ("product", "formula_cell") in codes
    assert ("manufacturer", "merged_non_anchor") in codes
    assert diagnostics["error_count"] == 2
    assert diagnostics["can_export"] is False


def test_safe_display_fixes_change_only_generated_copy(tmp_path: Path):
    template = tmp_path / "template.xlsx"
    output = tmp_path / "output.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    ws["A1"] = "Product"
    alignment = copy(ws["B1"].alignment)
    alignment.wrap_text = True
    ws["B1"].alignment = alignment
    ws.column_dimensions["B"].width = 4
    ws["A2"] = "Working Pressure"
    ws["B2"].number_format = "0"
    ws.column_dimensions["B"].width = 4
    wb.save(template)

    fill_template_with_mapping(
        template,
        output,
        {"product": "Industrial Pump A12", "pressure_operating": 4.5},
        {"product": "Data!B1", "pressure_operating": "Data!B2"},
        apply_safe_display_fixes=True,
    )

    original = load_workbook(template)
    completed = load_workbook(output)
    assert original["Data"].column_dimensions["B"].width == 4
    assert original["Data"]["B2"].number_format == "0"
    assert completed["Data"].column_dimensions["B"].width >= 10
    assert completed["Data"]["B2"].number_format == "General"
    assert completed["Data"]["B1"].alignment.wrap_text is not True


def test_preserve_mode_keeps_customer_cell_formatting(tmp_path: Path):
    template = tmp_path / "template.xlsx"
    output = tmp_path / "output.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    ws["B1"].number_format = "0"
    ws.column_dimensions["B"].width = 4
    wb.save(template)

    fill_template_with_mapping(
        template,
        output,
        {"pressure_operating": 4.5},
        {"pressure_operating": "Data!B1"},
    )

    completed = load_workbook(output)
    assert completed["Data"]["B1"].value == 4.5
    assert completed["Data"]["B1"].number_format == "0"
    assert completed["Data"].column_dimensions["B"].width == 4
