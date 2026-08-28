from openpyxl import load_workbook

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

    wb.save(output_path)
