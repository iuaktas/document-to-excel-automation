# Document-to-Excel Automation

**Turn vendor PDF datasheets into structured, validated Excel data — without rebuilding the existing workbook.**

A Python-based document processing and automation project for engineering, procurement, and other teams that regularly transfer technical data from PDF documents into spreadsheets. The project combines deterministic parsing, OCR, optional AI-assisted extraction, validation, and Excel template mapping in a web-based workflow.

![Document-to-Excel Automation Workflow](assets/images/workflow-demo.png)

*Original workflow demonstration showing the PDF-to-Excel processing concept.*

## Business Problem

Engineering and procurement teams often receive vendor datasheets as PDFs and manually transfer values such as operating pressure, temperature, flow rate, product name, and manufacturer into existing Excel templates.

Manual transcription is repetitive, difficult to scale, and prone to errors. This project aims to reduce that work while retaining the customer's spreadsheet structure and providing opportunities to review extracted data before export.

## Features

| Capability | Description |
| --- | --- |
| PDF ingestion | Extracts text from machine-readable PDFs using PyMuPDF. |
| OCR | Supports extraction from scanned or image-based documents, subject to OCR configuration and document quality. |
| Deterministic parsing | Uses rule-based extraction, label variants, and canonical engineering fields. |
| AI-assisted extraction | Includes an OpenAI provider and hybrid extraction components for more flexible document processing. |
| Unit normalization | Normalizes supported temperature, pressure, and flow-rate units. |
| Validation | Applies engineering sanity checks and flags missing or inconsistent values. |
| Traceability and review | Includes source evidence, field-level confidence information, and human-review status for uncertain values. |
| Excel template mapping | Maps structured data to an existing workbook using openpyxl, with a design goal of preserving layout and formulas. |
| Web interface | Provides a Vite-based interface and a FastAPI backend for document-processing workflows. |
| Batch workflow | Includes a multi-document workflow with Excel/ZIP export capabilities. |
| Automated tests | Includes regression, OCR, API, LLM extraction, and template-mapping tests. |

## Typical Workflow

1. Upload a vendor PDF or select a batch of documents.
2. Extract document text using the appropriate text or OCR path.
3. Convert extracted values into a structured schema using rule-based or configured AI-assisted extraction.
4. Normalize supported units and validate extracted fields.
5. Review source evidence and uncertain values where available.
6. Map the extracted data to the selected Excel template.
7. Export the completed workbook or batch results.

## Architecture

```text
                      Web interface (Vite)
                              |
                         FastAPI backend
                              |
                        PDF ingestion
                              |
                    Text extraction / OCR
                              |
                 Rule-based / AI-assisted extraction
                              |
                     Structured field schema
                              |
                Normalization and validation
                              |
                    Review and source evidence
                              |
                     Excel template mapping
                              |
                      Excel / batch export
```

The extraction layer does not write directly to Excel. Extracted values are first represented as structured data, validated, and then mapped to workbook cells. This separation makes the pipeline easier to test, debug, and extend.

## Example

Example vendor datasheet content:

```text
Product: Industrial Pump A12
Manufacturer: ABC Engineering
Minimum Temperature: 12 C
Maximum Temperature: 85 C
Operating Pressure: 4.5 bar
Design Pressure: 7.0 bar
Flow Rate: 120 m3/h
```

Example structured result:

```json
{
  "product": "Industrial Pump A12",
  "manufacturer": "ABC Engineering",
  "temperature_min": 12.0,
  "temperature_max": 85.0,
  "pressure_operating": 4.5,
  "pressure_design": 7.0,
  "flow_rate": 120.0
}
```

Example cell mapping from the original demo:

| Structured field | Excel cell |
| --- | --- |
| `temperature_min` | `B2` |
| `temperature_max` | `C2` |
| `pressure_operating` | `B3` |
| `pressure_design` | `C3` |
| `flow_rate` | `B4` |
| `product` | `G2` |
| `manufacturer` | `G3` |

Equivalent labels and supported units can be normalized into the same canonical field. For instance, `53.6 F` and `12 C` represent the same temperature, while pressure values expressed in kPa, MPa, or psi can be normalized to bar.

## Technology Stack

| Layer | Technologies |
| --- | --- |
| Backend | Python, FastAPI, Uvicorn |
| Document processing | PyMuPDF, OCR, rule-based parsing |
| AI extraction | OpenAI provider, structured schemas, hybrid extraction |
| Spreadsheet processing | openpyxl |
| Frontend | React, Vite, JavaScript, CSS |
| Testing | pytest |
| Version control | Git, GitHub |

## Project Structure

```text
document-to-excel-automation/
|-- main.py                        # Original command-line workflow
|-- app/
|   |-- main.py                    # FastAPI application
|   `-- __init__.py
|-- src/
|   |-- extractor.py               # Document text extraction
|   |-- parser.py                  # Rule-based field parsing
|   |-- validator.py               # Validation rules
|   |-- excel_writer.py            # Excel workbook output
|   |-- hybrid_extractor.py        # Hybrid extraction components
|   |-- llm_extractor.py           # LLM extraction components
|   |-- schemas.py                 # Structured data contracts
|   |-- template_mapper.py         # Excel template mapping
|   `-- providers/                 # AI provider implementation
|-- frontend/
|   |-- src/
|   |-- package.json
|   |-- package-lock.json
|   `-- vite.config.js
|-- scripts/
|   `-- try_openai_extraction.py
|-- examples/                      # Demo inputs, templates, and expected results
|-- assets/images/                 # Documentation images
|-- tests/                         # Automated tests
|-- requirements.txt
|-- requirements-dev.txt
|-- README.md
`-- LICENSE
```

## Getting Started

Run the following commands from the repository root. The backend and frontend start commands below reflect the local development workflow. Dependency versions and OCR/AI settings should be checked for the target environment.

### 1. Create a Python environment and install dependencies

Use a Python version compatible with the project's dependencies (the original project recommends Python 3.10+).

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

OCR and optional AI extraction may require additional runtime dependencies and configuration. Inspect the extraction/provider modules and dependency files for the applicable settings. Configure credentials locally; never commit actual API keys or `.env` files.

### 2. Start the backend

Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

macOS/Linux (with the virtual environment active):

```bash
python -m uvicorn app.main:app --reload --port 8000
```

API documentation: <http://127.0.0.1:8000/docs>

### 3. Start the frontend

In a separate terminal, from the repository root:

Windows PowerShell:

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

macOS/Linux:

```bash
cd frontend
npm ci
npm run dev
```

Install a Node.js version compatible with the Vite version declared in `frontend/package.json`.

Open <http://localhost:5173/> or the local URL printed by Vite. Keep both backend and frontend processes running.

### 4. Run the original command-line demo

From the repository root, with the Python environment active:

```bash
python main.py examples/input/vendor_datasheet.pdf examples/template/engineering_template.xlsx -o examples/output/completed_template.xlsx
```

The original demo prints structured extraction and validation results and writes a completed Excel workbook. This command uses the original demo files, rather than requiring the locally held scanned PDF.

## Testing

With the Python environment active, run:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

The test suite covers deterministic parsing, validation, OCR extraction, API behavior, LLM extraction, and Excel template mapping. Some tests may require additional dependencies or fixtures.

Build the frontend from the repository root:

```bash
npm --prefix frontend run build
```

On Windows PowerShell, use `npm.cmd --prefix frontend run build` if the PowerShell execution policy blocks `npm.ps1`.

## Validation and Reliability

Examples of engineering validation include:

- Minimum temperature must not exceed maximum temperature.
- Operating pressure greater than design pressure is flagged.
- Missing product or manufacturer metadata is flagged.
- Supported units are normalized before downstream use.
- Uncertain extractions can be flagged for human review.

Validation is separate from document extraction and workbook generation, so domain-specific rules can be expanded independently.

## Scope and Limitations

- The current domain focus is engineering and vendor datasheets; arbitrary document types and layouts are not guaranteed to work.
- OCR accuracy depends on scan quality, language, layout, and runtime configuration.
- AI-assisted extraction may produce incorrect or incomplete values and may incur provider charges. Review critical values before relying on them.
- Excel template compatibility and formula preservation need to be validated against each customer's workbook.
- The application is a local-development portfolio project, not a production-hosted SaaS service. Authentication, secure multi-user storage, and production deployment are outside the demonstrated scope.
- Do not submit confidential documents to an external AI provider without appropriate authorization and data-handling safeguards.

## Roadmap

### Reliability and release readiness

- Verify installation and automated tests from a clean repository checkout.
- Document OCR setup, AI provider configuration, and required environment variables.
- Verify Excel template preservation and batch exports using representative test documents.
- Add reproducible, non-confidential test fixtures where needed.
- Expand automated integration tests and improve error handling.

### Product development

- Improve the review interface and reusable template profiles.
- Expand supported terminology, layouts, and document categories.
- Add audit logging and persistent processing history.
- Evaluate PostgreSQL persistence, authentication, secure deployment, and API/ERP integration (including Odoo).

## Potential Business Applications

- Vendor datasheet processing and engineering data entry
- Procurement and technical document workflows
- Repeated spreadsheet population using existing business templates
- Custom PDF-to-Excel automation for domain-specific requirements

The project demonstrates an extensible automation pipeline rather than a universal PDF converter. New document formats, field definitions, and business rules can be evaluated for each use case.

## License

MIT. See [LICENSE](LICENSE).
