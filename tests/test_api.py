from io import BytesIO
from dataclasses import dataclass

from fastapi.testclient import TestClient
from openpyxl import load_workbook

import app.main as api_module
from src.extractor import PDFTextExtraction


client = TestClient(api_module.app)


@dataclass
class FakeEvidence:
    field: str
    raw_value: object
    normalized_value: object
    unit: str | None
    normalized_unit: str | None
    source_text: str
    line_number: int
    confidence: float
    review_status: str
    matched_label: str
    extractor: str = "rule-based-v2"


class FakeParsed:
    def __init__(self):
        self.evidence = {
            "temperature_min": FakeEvidence(
                field="temperature_min",
                raw_value=12.0,
                normalized_value=12.0,
                unit="C",
                normalized_unit="C",
                source_text="Minimum Temperature: 12 C",
                line_number=3,
                confidence=0.99,
                review_status="accepted",
                matched_label="Minimum Temperature",
            )
        }

    def to_dict(self):
        return {
            "product": "Industrial Pump A12",
            "manufacturer": "ABC Engineering",
            "temperature_min": 12.0,
            "temperature_max": 85.0,
            "pressure_operating": 4.5,
            "pressure_design": 7.0,
            "flow_rate": 120.0,
        }


def test_health():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_process_pdf_contract_includes_traceability(monkeypatch):
    monkeypatch.setattr(
        api_module,
        "extract_pdf_text",
        lambda _path: PDFTextExtraction(
            text="Minimum Temperature: 12 C",
            mode="text",
            total_pages=1,
            ocr_pages=[],
        ),
    )
    monkeypatch.setattr(
        api_module,
        "parse_vendor_text",
        lambda _text: FakeParsed(),
    )
    monkeypatch.setattr(
        api_module,
        "validate",
        lambda _data, _evidence=None: [],
    )

    response = client.post(
        "/api/process",
        files={
            "file": (
                "vendor.pdf",
                b"%PDF-1.4 fake test payload",
                "application/pdf",
            )
        },
    )

    assert response.status_code == 200

    payload = response.json()
    assert payload["filename"] == "vendor.pdf"
    assert payload["status"] == "ready"
    assert payload["data"]["temperature_min"] == 12.0
    assert payload["evidence"]["temperature_min"]["confidence"] == 0.99
    assert payload["evidence"]["temperature_min"]["line_number"] == 3
    assert (
        payload["evidence"]["temperature_min"]["source_text"]
        == "Minimum Temperature: 12 C"
    )
    assert payload["review_required"] == []
    assert payload["extraction"]["mode"] == "text"
    assert payload["extraction"]["ocr_used"] is False


def test_process_marks_low_confidence_evidence_for_review(monkeypatch):
    parsed = FakeParsed()
    parsed.evidence["temperature_min"].confidence = 0.84
    parsed.evidence["temperature_min"].review_status = "review"

    monkeypatch.setattr(
        api_module,
        "extract_pdf_text",
        lambda _path: PDFTextExtraction(
            text="Minimum Temperature: 12",
            mode="text",
            total_pages=1,
            ocr_pages=[],
        ),
    )
    monkeypatch.setattr(
        api_module,
        "parse_vendor_text",
        lambda _text: parsed,
    )

    response = client.post(
        "/api/process",
        files={
            "file": (
                "vendor.pdf",
                b"%PDF-1.4 fake test payload",
                "application/pdf",
            )
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "review"
    assert "temperature_min" in payload["review_required"]
    assert any(
        item.get("field") == "temperature_min"
        and item.get("status") == "review"
        for item in payload["validation"]
    )



def test_process_marks_ocr_document_for_human_review(monkeypatch):
    monkeypatch.setattr(
        api_module,
        "extract_pdf_text",
        lambda _path: PDFTextExtraction(
            text="Minimum Temperature: 12 C",
            mode="ocr",
            total_pages=1,
            ocr_pages=[1],
        ),
    )
    monkeypatch.setattr(
        api_module,
        "parse_vendor_text",
        lambda _text: FakeParsed(),
    )
    monkeypatch.setattr(
        api_module,
        "validate",
        lambda _data, _evidence=None: [],
    )

    response = client.post(
        "/api/process",
        files={
            "file": (
                "scanned.pdf",
                b"%PDF-1.4 fake scanned payload",
                "application/pdf",
            )
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "review"
    assert payload["extraction"]["mode"] == "ocr"
    assert payload["extraction"]["ocr_used"] is True
    assert payload["extraction"]["ocr_pages"] == [1]

def test_rejects_non_pdf():
    response = client.post(
        "/api/process",
        files={
            "file": (
                "notes.txt",
                b"hello",
                "text/plain",
            )
        },
    )

    assert response.status_code == 415


def test_export_excel_uses_reviewed_values():
    response = client.post(
        "/api/export",
        json={
            "data": {
                "product": "Reviewed Pump X9",
                "manufacturer": "Reviewed Engineering",
                "temperature_min": "10",
                "temperature_max": "90",
                "pressure_operating": "4,75",
                "pressure_design": "8",
                "flow_rate": "140",
            }
        },
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert "completed_engineering_template.xlsx" in response.headers[
        "content-disposition"
    ]

    workbook = load_workbook(BytesIO(response.content))
    sheet = workbook["Technical Data"]

    assert sheet["G2"].value == "Reviewed Pump X9"
    assert sheet["G3"].value == "Reviewed Engineering"
    assert sheet["B2"].value == 10
    assert sheet["C2"].value == 90
    assert sheet["B3"].value == 4.75
    assert sheet["C3"].value == 8
    assert sheet["B4"].value == 140

    # General keeps whole numbers clean while allowing locale-aware decimals.
    assert sheet["B2"].number_format == "General"
    assert sheet["B3"].number_format == "General"
    assert sheet["B4"].number_format == "General"
    assert sheet["D2"].value == "°C"
    assert sheet["D4"].value == "m³/h"
    assert sheet.column_dimensions["B"].width >= 12
    assert sheet.column_dimensions["G"].width >= 30
    assert not sheet["G2"].alignment.wrap_text


def test_export_rejects_invalid_numeric_value():
    response = client.post(
        "/api/export",
        json={
            "data": {
                "pressure_operating": "not-a-number",
            }
        },
    )

    assert response.status_code == 422
    assert "pressure_operating must be a numeric value" in response.json()[
        "detail"
    ]


def test_analyze_customer_template_suggests_starter_mapping():
    template_path = api_module.DEFAULT_TEMPLATE_PATH
    with open(template_path, "rb") as template_file:
        response = client.post(
            "/api/template/analyze",
            files={
                "template": (
                    "customer_template.xlsx",
                    template_file.read(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["filename"] == "customer_template.xlsx"
    assert payload["mapped_count"] == 7
    assert payload["field_count"] == 7
    assert payload["suggestions"]["temperature_min"]["target"] == "'Technical Data'!B2"
    assert payload["suggestions"]["temperature_max"]["target"] == "'Technical Data'!C2"
    assert payload["suggestions"]["pressure_operating"]["target"] == "'Technical Data'!B3"
    assert payload["suggestions"]["pressure_design"]["target"] == "'Technical Data'!C3"
    assert payload["suggestions"]["flow_rate"]["target"] == "'Technical Data'!B4"
    assert payload["suggestions"]["product"]["target"] == "'Technical Data'!G2"
    assert payload["suggestions"]["manufacturer"]["target"] == "'Technical Data'!G3"


def test_custom_export_uses_uploaded_template_and_mapping():
    import json

    mapping = {
        "product": "'Technical Data'!G2",
        "manufacturer": "'Technical Data'!G3",
        "temperature_min": "'Technical Data'!B2",
        "temperature_max": "'Technical Data'!C2",
        "pressure_operating": "'Technical Data'!B3",
        "pressure_design": "'Technical Data'!C3",
        "flow_rate": "'Technical Data'!B4",
    }
    data = {
        "product": "Customer Pump Z2",
        "manufacturer": "Template Corp",
        "temperature_min": "11",
        "temperature_max": "88",
        "pressure_operating": "4,6",
        "pressure_design": "7.5",
        "flow_rate": "135",
    }

    with open(api_module.DEFAULT_TEMPLATE_PATH, "rb") as template_file:
        response = client.post(
            "/api/export/custom",
            files={
                "template": (
                    "my_existing_template.xlsx",
                    template_file.read(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
            data={
                "data_json": json.dumps(data),
                "mapping_json": json.dumps(mapping),
                "source_filename": "vendor.pdf",
            },
        )

    assert response.status_code == 200
    assert "completed_my_existing_template.xlsx" in response.headers[
        "content-disposition"
    ]

    workbook = load_workbook(BytesIO(response.content))
    sheet = workbook["Technical Data"]
    assert sheet["G2"].value == "Customer Pump Z2"
    assert sheet["G3"].value == "Template Corp"
    assert sheet["B2"].value == 11
    assert sheet["C2"].value == 88
    assert sheet["B3"].value == 4.6
    assert sheet["C3"].value == 7.5
    assert sheet["B4"].value == 135
    # Custom-template export does not restyle or rewrite the customer's units.
    assert sheet["D2"].value == "C"
    assert sheet["D4"].value == "m3/h"


def test_template_analysis_rejects_non_xlsx():
    response = client.post(
        "/api/template/analyze",
        files={
            "template": (
                "template.xls",
                b"not an xlsx workbook",
                "application/vnd.ms-excel",
            )
        },
    )
    assert response.status_code == 415


def test_custom_export_protects_formula_cells():
    import json
    from openpyxl import Workbook

    buffer = BytesIO()
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Input"
    sheet["A1"] = "Product"
    sheet["B1"] = "=A1"
    workbook.save(buffer)

    response = client.post(
        "/api/export/custom",
        files={
            "template": (
                "formula_template.xlsx",
                buffer.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={
            "data_json": json.dumps({"product": "Pump"}),
            "mapping_json": json.dumps({"product": "Input!B1"}),
        },
    )

    assert response.status_code == 422
    assert "formula cells are protected" in response.json()["detail"]


def test_template_diagnostics_endpoint_reports_safe_fixes():
    import json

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

    with open(api_module.DEFAULT_TEMPLATE_PATH, "rb") as template_file:
        response = client.post(
            "/api/template/diagnose",
            files={
                "template": (
                    "customer.xlsx",
                    template_file.read(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
            data={
                "data_json": json.dumps(data),
                "mapping_json": json.dumps(mapping),
            },
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["filename"] == "customer.xlsx"
    assert payload["can_export"] is True
    assert payload["warning_count"] > 0
    assert payload["safe_fix_count"] > 0


def test_custom_export_safe_display_mode_fixes_copy():
    import json

    mapping = {
        "product": "'Technical Data'!G2",
        "pressure_operating": "'Technical Data'!B3",
        "flow_rate": "'Technical Data'!B4",
    }
    data = {
        "product": "Industrial Pump A12",
        "pressure_operating": "4,5",
        "flow_rate": "120",
    }

    with open(api_module.DEFAULT_TEMPLATE_PATH, "rb") as template_file:
        response = client.post(
            "/api/export/custom",
            files={
                "template": (
                    "customer.xlsx",
                    template_file.read(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
            data={
                "data_json": json.dumps(data),
                "mapping_json": json.dumps(mapping),
                "display_mode": "safe",
            },
        )

    assert response.status_code == 200
    workbook = load_workbook(BytesIO(response.content))
    sheet = workbook["Technical Data"]
    assert sheet["B3"].value == 4.5
    assert sheet["B3"].number_format == "General"
    assert sheet.column_dimensions["B"].width >= 10
    assert sheet.column_dimensions["G"].width >= 20
    assert sheet["G2"].alignment.wrap_text is not True


def test_batch_process_two_pdfs(monkeypatch):
    results = iter(
        [
            {
                "data": {"product": "Pump A"},
                "evidence": {},
                "review_required": [],
                "validation": [],
                "status": "ready",
                "extraction": {"mode": "text", "ocr_used": False, "ocr_pages": [], "total_pages": 1},
            },
            {
                "data": {"product": "Pump B"},
                "evidence": {},
                "review_required": [],
                "validation": [],
                "status": "review",
                "extraction": {"mode": "ocr", "ocr_used": True, "ocr_pages": [1], "total_pages": 1},
            },
        ]
    )
    monkeypatch.setattr(api_module, "process_pdf_path", lambda _path: next(results))

    response = client.post(
        "/api/batch/process",
        files=[
            ("files", ("vendor_a.pdf", b"%PDF fake a", "application/pdf")),
            ("files", ("vendor_b.pdf", b"%PDF fake b", "application/pdf")),
        ],
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["document_count"] == 2
    assert payload["ready_count"] == 1
    assert payload["review_count"] == 1
    assert payload["error_count"] == 0
    assert payload["documents"][0]["filename"] == "vendor_a.pdf"
    assert payload["documents"][1]["data"]["product"] == "Pump B"


def test_batch_process_keeps_other_documents_when_one_fails(monkeypatch):
    calls = iter([{"product": "Good Pump"}, ValueError("Unreadable scanned page")])

    def fake_process(_path):
        item = next(calls)
        if isinstance(item, Exception):
            raise item
        return {
            "data": item,
            "evidence": {},
            "review_required": [],
            "validation": [],
            "status": "ready",
            "extraction": {"mode": "text", "ocr_used": False, "ocr_pages": [], "total_pages": 1},
        }

    monkeypatch.setattr(api_module, "process_pdf_path", fake_process)

    response = client.post(
        "/api/batch/process",
        files=[
            ("files", ("good.pdf", b"%PDF good", "application/pdf")),
            ("files", ("bad.pdf", b"%PDF bad", "application/pdf")),
        ],
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["ready_count"] == 1
    assert payload["error_count"] == 1
    assert payload["documents"][0]["data"]["product"] == "Good Pump"
    assert payload["documents"][1]["status"] == "error"
    assert "Unreadable scanned page" in payload["documents"][1]["error"]


def test_batch_process_enforces_file_limit():
    files = [
        ("files", (f"vendor_{index}.pdf", b"%PDF fake", "application/pdf"))
        for index in range(api_module.MAX_BATCH_FILES + 1)
    ]
    response = client.post("/api/batch/process", files=files)
    assert response.status_code == 422
    assert str(api_module.MAX_BATCH_FILES) in response.json()["detail"]


def test_batch_export_returns_zip_with_workbooks_and_manifest():
    import json
    import zipfile

    mapping = {
        "product": "'Technical Data'!G2",
        "manufacturer": "'Technical Data'!G3",
        "temperature_min": "'Technical Data'!B2",
        "temperature_max": "'Technical Data'!C2",
        "pressure_operating": "'Technical Data'!B3",
        "pressure_design": "'Technical Data'!C3",
        "flow_rate": "'Technical Data'!B4",
    }
    documents = [
        {
            "filename": "vendor_alpha.pdf",
            "status": "ready",
            "error": None,
            "data": {
                "product": "Alpha Pump",
                "manufacturer": "Alpha Corp",
                "temperature_min": 10,
                "temperature_max": 80,
                "pressure_operating": 4.25,
                "pressure_design": 7,
                "flow_rate": 100,
            },
        },
        {
            "filename": "vendor_beta.pdf",
            "status": "review",
            "error": None,
            "data": {
                "product": "Beta Pump",
                "manufacturer": "Beta Corp",
                "temperature_min": 12,
                "temperature_max": 90,
                "pressure_operating": 4.5,
                "pressure_design": 8,
                "flow_rate": 130,
            },
        },
    ]

    with open(api_module.DEFAULT_TEMPLATE_PATH, "rb") as template_file:
        response = client.post(
            "/api/batch/export",
            files={
                "template": (
                    "customer.xlsx",
                    template_file.read(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
            data={
                "documents_json": json.dumps(documents),
                "mapping_json": json.dumps(mapping),
                "display_mode": "safe",
            },
        )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/zip")
    with zipfile.ZipFile(BytesIO(response.content)) as archive:
        names = set(archive.namelist())
        assert "completed_vendor_alpha.xlsx" in names
        assert "completed_vendor_beta.xlsx" in names
        assert "batch_manifest.csv" in names

        alpha = load_workbook(BytesIO(archive.read("completed_vendor_alpha.xlsx")))
        beta = load_workbook(BytesIO(archive.read("completed_vendor_beta.xlsx")))
        assert alpha["Technical Data"]["G2"].value == "Alpha Pump"
        assert alpha["Technical Data"]["B3"].value == 4.25
        assert beta["Technical Data"]["G2"].value == "Beta Pump"
        assert beta["Technical Data"]["B4"].value == 130

        manifest = archive.read("batch_manifest.csv").decode("utf-8-sig")
        assert "vendor_alpha.pdf" in manifest
        assert "vendor_beta.pdf" in manifest
        assert "exported" in manifest


def test_batch_export_uniquifies_duplicate_source_names():
    import json
    import zipfile

    mapping = {"product": "'Technical Data'!G2"}
    documents = [
        {"filename": "vendor.pdf", "status": "ready", "data": {"product": "One"}},
        {"filename": "vendor.pdf", "status": "ready", "data": {"product": "Two"}},
    ]

    with open(api_module.DEFAULT_TEMPLATE_PATH, "rb") as template_file:
        response = client.post(
            "/api/batch/export",
            files={
                "template": (
                    "customer.xlsx",
                    template_file.read(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
            data={
                "documents_json": json.dumps(documents),
                "mapping_json": json.dumps(mapping),
            },
        )

    assert response.status_code == 200
    with zipfile.ZipFile(BytesIO(response.content)) as archive:
        names = set(archive.namelist())
        assert "completed_vendor.xlsx" in names
        assert "completed_vendor_2.xlsx" in names
