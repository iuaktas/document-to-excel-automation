from __future__ import annotations

import csv
import io
import json
import os
import re
import tempfile
import zipfile
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from src.excel_writer import fill_template
from src.template_mapper import (
    analyze_template,
    diagnose_template_mapping,
    fill_template_with_mapping,
)
from src.extractor import OCRUnavailableError, extract_pdf_text
from src.parser import parse_vendor_text
from src.validator import validate


app = FastAPI(
    title="Document-to-Excel Automation API",
    version="0.6.0",
    description=(
        "Upload a vendor PDF, extract native text or use local OCR for scanned "
        "pages, review structured engineering data with source evidence and "
        "confidence, analyze a customer-provided Excel template, map fields to cells, "
        "diagnose display risks, export reviewed values without rebuilding the workbook, "
        "and process multiple vendor PDFs through one reviewed template mapping."
    ),
)

# Local development origins for the React frontend.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TEMPLATE_PATH = (
    PROJECT_ROOT / "examples" / "template" / "engineering_template.xlsx"
)

MAX_BATCH_FILES = 20

NUMERIC_FIELDS = {
    "temperature_min",
    "temperature_max",
    "pressure_operating",
    "pressure_design",
    "flow_rate",
}


def _to_plain_dict(parsed: Any) -> dict:
    if isinstance(parsed, dict):
        return parsed

    if hasattr(parsed, "to_dict"):
        return parsed.to_dict()

    raise TypeError(
        f"Unsupported parser output type: {type(parsed).__name__}"
    )


def _serialize_evidence_item(item: Any) -> dict[str, Any]:
    if isinstance(item, dict):
        return dict(item)

    if hasattr(item, "to_dict"):
        return item.to_dict()

    if is_dataclass(item):
        return asdict(item)

    # Best-effort compatibility for provider-specific evidence objects.
    fields = (
        "field",
        "raw_value",
        "normalized_value",
        "value",
        "unit",
        "normalized_unit",
        "source_text",
        "line_number",
        "page",
        "confidence",
        "review_status",
        "matched_label",
        "extractor",
    )
    return {
        field: getattr(item, field)
        for field in fields
        if hasattr(item, field)
    }


def _extract_evidence(parsed: Any) -> tuple[dict[str, dict], list[str]]:
    """Return JSON-safe field evidence and the fields that need review."""
    evidence: dict[str, dict] = {}
    review_required: list[str] = []

    if hasattr(parsed, "to_structured_dict"):
        structured = parsed.to_structured_dict()
        raw_evidence = structured.get("evidence") or {}
        evidence = {
            name: _serialize_evidence_item(item)
            for name, item in raw_evidence.items()
        }
        review_required = list(structured.get("review_required") or [])
        return evidence, review_required

    raw_evidence = getattr(parsed, "evidence", None)
    if isinstance(raw_evidence, dict):
        evidence = {
            name: _serialize_evidence_item(item)
            for name, item in raw_evidence.items()
        }
        review_required = [
            name
            for name, item in evidence.items()
            if item.get("review_status") == "review"
        ]

    return evidence, review_required


def _run_validation(
    parsed: Any,
    plain_data: dict,
    evidence: dict[str, dict],
) -> list:
    """Run validation while preserving compatibility with older validators."""
    raw_evidence = getattr(parsed, "evidence", None)

    # Current V2 validator accepts plain values + evidence objects.
    try:
        findings = validate(plain_data, raw_evidence or evidence)
    except TypeError:
        try:
            findings = validate(plain_data)
        except (TypeError, AttributeError):
            findings = validate(parsed)

    if findings is None:
        return []

    return findings


def _review_status(findings: list, review_required: list[str]) -> str:
    if review_required:
        return "review"

    if not findings:
        return "ready"

    for finding in findings:
        if isinstance(finding, dict):
            if finding.get("status") in {"error", "warning", "review"}:
                return "review"

    return "review"


def _coerce_reviewed_data(data: dict[str, Any]) -> dict[str, Any]:
    """Convert edited numeric form values back to numbers before Excel export."""
    cleaned = dict(data)

    for field in NUMERIC_FIELDS:
        value = cleaned.get(field)

        if value is None or value == "":
            cleaned[field] = None
            continue

        if isinstance(value, str):
            # Accept both 4.5 and 4,5 from browser/localized manual edits.
            normalized = value.strip().replace(",", ".")
            try:
                cleaned[field] = float(normalized)
            except ValueError as exc:
                raise ValueError(
                    f"{field} must be a numeric value. Received: {value!r}"
                ) from exc

    return cleaned


def process_pdf_path(pdf_path: str) -> dict:
    extraction = extract_pdf_text(pdf_path)
    text = extraction.text

    if not text or not text.strip():
        raise ValueError(
            "No readable text could be extracted from this PDF, even after OCR."
        )

    parsed = parse_vendor_text(text)
    data = _to_plain_dict(parsed)
    evidence, review_required = _extract_evidence(parsed)
    findings = _run_validation(parsed, data, evidence)

    status = _review_status(findings, review_required)

    # OCR can introduce character-level recognition mistakes even when the
    # deterministic field parser is confident. Keep the values editable and
    # require a human review whenever OCR was used.
    if extraction.ocr_pages:
        status = "review"

    return {
        "data": data,
        "evidence": evidence,
        "review_required": review_required,
        "validation": findings,
        "status": status,
        "extraction": extraction.to_dict(),
    }


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "service": "document-to-excel-api",
    }


@app.post("/api/process")
async def process_document(
    file: UploadFile = File(...),
) -> dict:
    filename = file.filename or "document.pdf"

    if not filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=415,
            detail="Only PDF files are supported in this milestone.",
        )

    # Avoid trusting a user-supplied filename as a filesystem path.
    suffix = ".pdf"
    temp_path = None

    try:
        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=suffix,
        ) as temp_file:
            temp_path = temp_file.name

            while chunk := await file.read(1024 * 1024):
                temp_file.write(chunk)

        result = process_pdf_path(temp_path)

        return {
            "filename": filename,
            **result,
        }

    except OCRUnavailableError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    except Exception as exc:
        # During development we expose a concise error message.
        # Production will replace this with structured logging/error IDs.
        raise HTTPException(
            status_code=500,
            detail=f"Document processing failed: {exc}",
        ) from exc

    finally:
        await file.close()

        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)


@app.post("/api/export")
def export_excel(
    payload: dict[str, Any] = Body(...),
) -> StreamingResponse:
    """
    Write user-reviewed values into the existing engineering Excel template
    and return the completed workbook as a downloadable .xlsx file.
    """
    raw_data = payload.get("data")

    if not isinstance(raw_data, dict):
        raise HTTPException(
            status_code=422,
            detail="Request must contain a 'data' object.",
        )

    if not DEFAULT_TEMPLATE_PATH.exists():
        raise HTTPException(
            status_code=500,
            detail="Excel template could not be found on the server.",
        )

    temp_output_path = None

    try:
        reviewed_data = _coerce_reviewed_data(raw_data)

        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=".xlsx",
        ) as temp_output:
            temp_output_path = temp_output.name

        fill_template(
            str(DEFAULT_TEMPLATE_PATH),
            temp_output_path,
            reviewed_data,
        )

        with open(temp_output_path, "rb") as completed_file:
            workbook_bytes = completed_file.read()

        download_name = "completed_engineering_template.xlsx"

        return StreamingResponse(
            io.BytesIO(workbook_bytes),
            media_type=(
                "application/vnd.openxmlformats-officedocument."
                "spreadsheetml.sheet"
            ),
            headers={
                "Content-Disposition": (
                    f'attachment; filename="{download_name}"'
                )
            },
        )

    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    except HTTPException:
        raise

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Excel export failed: {exc}",
        ) from exc

    finally:
        if temp_output_path and os.path.exists(temp_output_path):
            os.remove(temp_output_path)


def _safe_download_stem(filename: str | None) -> str:
    stem = Path(filename or "template.xlsx").stem
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._")
    return cleaned or "template"


async def _write_upload_to_temp(upload: UploadFile, suffix: str) -> str:
    temp_path = None
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp_file:
        temp_path = temp_file.name
        while chunk := await upload.read(1024 * 1024):
            temp_file.write(chunk)
    return temp_path


@app.post("/api/template/analyze")
async def analyze_excel_template(
    template: UploadFile = File(...),
) -> dict:
    """
    Inspect a customer-provided .xlsx file and propose canonical field → cell
    mappings. The workbook is not stored; the browser keeps the original file.
    """
    filename = template.filename or "template.xlsx"
    if not filename.lower().endswith(".xlsx"):
        raise HTTPException(
            status_code=415,
            detail="Only .xlsx Excel templates are supported in this milestone.",
        )

    temp_path = None
    try:
        temp_path = await _write_upload_to_temp(template, ".xlsx")
        analysis = analyze_template(temp_path)
        return {
            **analysis,
            "filename": filename,
        }
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Excel template analysis failed: {exc}",
        ) from exc
    finally:
        await template.close()
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)


@app.post("/api/template/diagnose")
async def diagnose_customer_template(
    template: UploadFile = File(...),
    data_json: str = Form(...),
    mapping_json: str = Form(...),
) -> dict:
    """
    Check mapped Excel cells for formula/merge conflicts and display risks.

    This endpoint never mutates the uploaded workbook. Safe display fixes, when
    requested later during export, are applied only to the generated copy.
    """
    filename = template.filename or "template.xlsx"
    if not filename.lower().endswith(".xlsx"):
        raise HTTPException(
            status_code=415,
            detail="Only .xlsx Excel templates are supported in this milestone.",
        )

    try:
        raw_data = json.loads(data_json)
        mapping = json.loads(mapping_json)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=422,
            detail="data_json and mapping_json must contain valid JSON.",
        ) from exc

    if not isinstance(raw_data, dict):
        raise HTTPException(status_code=422, detail="data_json must be an object.")
    if not isinstance(mapping, dict):
        raise HTTPException(status_code=422, detail="mapping_json must be an object.")

    template_path = None
    try:
        reviewed_data = _coerce_reviewed_data(raw_data)
        template_path = await _write_upload_to_temp(template, ".xlsx")
        diagnostics = diagnose_template_mapping(
            template_path,
            reviewed_data,
            mapping,
        )
        return {
            "filename": filename,
            **diagnostics,
        }
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Excel template diagnostics failed: {exc}",
        ) from exc
    finally:
        await template.close()
        if template_path and os.path.exists(template_path):
            os.remove(template_path)


@app.post("/api/export/custom")
async def export_custom_excel(
    template: UploadFile = File(...),
    data_json: str = Form(...),
    mapping_json: str = Form(...),
    source_filename: str | None = Form(None),
    display_mode: str = Form("preserve"),
) -> StreamingResponse:
    """
    Write user-reviewed values into a customer-provided .xlsx using the
    user-reviewed field mapping and return the completed workbook.
    """
    filename = template.filename or "template.xlsx"
    if not filename.lower().endswith(".xlsx"):
        raise HTTPException(
            status_code=415,
            detail="Only .xlsx Excel templates are supported in this milestone.",
        )

    try:
        raw_data = json.loads(data_json)
        mapping = json.loads(mapping_json)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=422,
            detail="data_json and mapping_json must contain valid JSON.",
        ) from exc

    if not isinstance(raw_data, dict):
        raise HTTPException(status_code=422, detail="data_json must be an object.")
    if not isinstance(mapping, dict):
        raise HTTPException(status_code=422, detail="mapping_json must be an object.")
    if display_mode not in {"preserve", "safe"}:
        raise HTTPException(
            status_code=422,
            detail="display_mode must be either 'preserve' or 'safe'.",
        )

    template_path = None
    output_path = None
    try:
        reviewed_data = _coerce_reviewed_data(raw_data)
        template_path = await _write_upload_to_temp(template, ".xlsx")

        with tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx") as temp_output:
            output_path = temp_output.name

        fill_template_with_mapping(
            template_path,
            output_path,
            reviewed_data,
            mapping,
            apply_safe_display_fixes=(display_mode == "safe"),
        )

        with open(output_path, "rb") as completed_file:
            workbook_bytes = completed_file.read()

        download_name = f"completed_{_safe_download_stem(filename)}.xlsx"
        return StreamingResponse(
            io.BytesIO(workbook_bytes),
            media_type=(
                "application/vnd.openxmlformats-officedocument."
                "spreadsheetml.sheet"
            ),
            headers={
                "Content-Disposition": f'attachment; filename="{download_name}"'
            },
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Custom Excel export failed: {exc}",
        ) from exc
    finally:
        await template.close()
        for path in (template_path, output_path):
            if path and os.path.exists(path):
                os.remove(path)

@app.post("/api/batch/process")
async def process_batch_documents(
    files: list[UploadFile] = File(...),
) -> dict:
    """Process multiple vendor PDFs through the same extraction pipeline.

    Batch processing is intentionally sequential in this milestone so OCR and
    parser behavior remain deterministic on a laptop. A failure in one document
    does not discard the successful documents.
    """
    if not files:
        raise HTTPException(status_code=422, detail="Choose at least one PDF file.")

    if len(files) > MAX_BATCH_FILES:
        raise HTTPException(
            status_code=422,
            detail=f"Batch limit is {MAX_BATCH_FILES} PDF files per run.",
        )

    documents: list[dict[str, Any]] = []

    for upload in files:
        filename = upload.filename or "document.pdf"
        temp_path = None

        if not filename.lower().endswith(".pdf"):
            documents.append(
                {
                    "filename": filename,
                    "status": "error",
                    "error": "Only PDF files are supported.",
                    "data": {},
                    "evidence": {},
                    "review_required": [],
                    "validation": [],
                    "extraction": None,
                }
            )
            await upload.close()
            continue

        try:
            temp_path = await _write_upload_to_temp(upload, ".pdf")
            result = process_pdf_path(temp_path)
            documents.append(
                {
                    "filename": filename,
                    "error": None,
                    **result,
                }
            )
        except (OCRUnavailableError, ValueError) as exc:
            documents.append(
                {
                    "filename": filename,
                    "status": "error",
                    "error": str(exc),
                    "data": {},
                    "evidence": {},
                    "review_required": [],
                    "validation": [],
                    "extraction": None,
                }
            )
        except Exception as exc:
            documents.append(
                {
                    "filename": filename,
                    "status": "error",
                    "error": f"Document processing failed: {exc}",
                    "data": {},
                    "evidence": {},
                    "review_required": [],
                    "validation": [],
                    "extraction": None,
                }
            )
        finally:
            await upload.close()
            if temp_path and os.path.exists(temp_path):
                os.remove(temp_path)

    ready_count = sum(1 for item in documents if item.get("status") == "ready")
    review_count = sum(1 for item in documents if item.get("status") == "review")
    error_count = sum(1 for item in documents if item.get("status") == "error")

    return {
        "document_count": len(documents),
        "ready_count": ready_count,
        "review_count": review_count,
        "error_count": error_count,
        "documents": documents,
    }


def _unique_batch_output_name(filename: str, used_names: set[str]) -> str:
    base = f"completed_{_safe_download_stem(filename)}.xlsx"
    if base not in used_names:
        used_names.add(base)
        return base

    stem = Path(base).stem
    counter = 2
    while True:
        candidate = f"{stem}_{counter}.xlsx"
        if candidate not in used_names:
            used_names.add(candidate)
            return candidate
        counter += 1


@app.post("/api/batch/export")
async def export_batch_excel(
    template: UploadFile = File(...),
    documents_json: str = Form(...),
    mapping_json: str = Form(...),
    display_mode: str = Form("preserve"),
) -> StreamingResponse:
    """Generate one completed workbook per successful batch document.

    The same reviewed template mapping is reused for every PDF. The response is
    a ZIP archive containing the completed workbooks plus a CSV manifest.
    """
    filename = template.filename or "template.xlsx"
    if not filename.lower().endswith(".xlsx"):
        raise HTTPException(
            status_code=415,
            detail="Only .xlsx Excel templates are supported in this milestone.",
        )

    try:
        documents = json.loads(documents_json)
        mapping = json.loads(mapping_json)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=422,
            detail="documents_json and mapping_json must contain valid JSON.",
        ) from exc

    if not isinstance(documents, list):
        raise HTTPException(status_code=422, detail="documents_json must be a list.")
    if not isinstance(mapping, dict):
        raise HTTPException(status_code=422, detail="mapping_json must be an object.")
    if display_mode not in {"preserve", "safe"}:
        raise HTTPException(
            status_code=422,
            detail="display_mode must be either 'preserve' or 'safe'.",
        )

    template_path = None
    temp_outputs: list[str] = []

    try:
        template_path = await _write_upload_to_temp(template, ".xlsx")
        zip_buffer = io.BytesIO()
        used_names: set[str] = set()
        manifest_rows: list[dict[str, str]] = []
        exported_count = 0

        with zipfile.ZipFile(zip_buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
            for index, document in enumerate(documents, start=1):
                if not isinstance(document, dict):
                    manifest_rows.append(
                        {
                            "source_filename": f"item_{index}",
                            "output_filename": "",
                            "document_status": "error",
                            "export_status": "skipped",
                            "notes": "Invalid batch document payload.",
                        }
                    )
                    continue

                source_filename = str(document.get("filename") or f"document_{index}.pdf")
                document_status = str(document.get("status") or "unknown")
                error = document.get("error")
                raw_data = document.get("data")

                if error or not isinstance(raw_data, dict) or not raw_data:
                    manifest_rows.append(
                        {
                            "source_filename": source_filename,
                            "output_filename": "",
                            "document_status": document_status,
                            "export_status": "skipped",
                            "notes": str(error or "No extracted data available."),
                        }
                    )
                    continue

                reviewed_data = _coerce_reviewed_data(raw_data)
                with tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx") as temp_output:
                    output_path = temp_output.name
                    temp_outputs.append(output_path)

                fill_template_with_mapping(
                    template_path,
                    output_path,
                    reviewed_data,
                    mapping,
                    apply_safe_display_fixes=(display_mode == "safe"),
                )

                output_name = _unique_batch_output_name(source_filename, used_names)
                archive.write(output_path, arcname=output_name)
                exported_count += 1
                manifest_rows.append(
                    {
                        "source_filename": source_filename,
                        "output_filename": output_name,
                        "document_status": document_status,
                        "export_status": "exported",
                        "notes": "",
                    }
                )

            if exported_count == 0:
                raise ValueError("No successfully processed documents are available for export.")

            manifest_buffer = io.StringIO(newline="")
            writer = csv.DictWriter(
                manifest_buffer,
                fieldnames=[
                    "source_filename",
                    "output_filename",
                    "document_status",
                    "export_status",
                    "notes",
                ],
            )
            writer.writeheader()
            writer.writerows(manifest_rows)
            archive.writestr("batch_manifest.csv", manifest_buffer.getvalue().encode("utf-8-sig"))

        zip_buffer.seek(0)
        return StreamingResponse(
            zip_buffer,
            media_type="application/zip",
            headers={
                "Content-Disposition": 'attachment; filename="completed_vendor_batch.zip"'
            },
        )

    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Batch Excel export failed: {exc}",
        ) from exc
    finally:
        await template.close()
        if template_path and os.path.exists(template_path):
            os.remove(template_path)
        for path in temp_outputs:
            if path and os.path.exists(path):
                os.remove(path)

