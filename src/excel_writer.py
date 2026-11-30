from openpyxl import load_workbook
from openpyxl.styles import Alignment


def _format_output_sheet(ws):
    """Keep the source template style but make populated values readable."""
    # Let Excel display integers as integers and decimals using the user's
    # locale (e.g. 4,5 in Turkish Excel) without leaving a trailing comma.
    for cell in ("B2", "C2", "B3", "C3", "B4"):
        ws[cell].number_format = "General"
        ws[cell].alignment = Alignment(
            horizontal="center",
            vertical="center",
            wrap_text=False,
        )

    # Canonical engineering units used by the normalized output contract.
    ws["D2"] = "°C"
    ws["D3"] = "bar"
    ws["D4"] = "m³/h"

    # The starter template is intentionally compact. Widen only the columns
    # needed for exported content instead of rebuilding the workbook style.
    widths = {
        "A": 22,
        "B": 12,
        "C": 12,
        "D": 12,
        "F": 20,
        "G": 32,
    }
    for column, width in widths.items():
        ws.column_dimensions[column].width = width

    # Product/manufacturer should stay on one readable line where possible.
    for cell in ("G2", "G3"):
        ws[cell].alignment = Alignment(
            horizontal="left",
            vertical="center",
            wrap_text=False,
        )

    # Avoid tall rows inherited from narrow wrapped cells.
    for row in (1, 2, 3, 4):
        ws.row_dimensions[row].height = 22


def fill_template(template_path: str, output_path: str, data: dict):
    wb = load_workbook(template_path)
    ws = wb["Technical Data"]

    mapping = {
        "temperature_min": "B2",
        "temperature_max": "C2",
        "pressure_operating": "B3",
        "pressure_design": "C3",
        "flow_rate": "B4",
        "product": "G2",
        "manufacturer": "G3",
    }

    for field, cell in mapping.items():
        if data.get(field) is not None:
            ws[cell] = data[field]

    _format_output_sheet(ws)
    wb.save(output_path)
