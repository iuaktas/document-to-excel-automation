# Document-to-Excel Automation

A Python portfolio project that extracts structured engineering data from vendor PDF datasheets, validates the extracted values, and writes them into a predefined Excel template without rebuilding the workbook.

## Problem

Engineering and procurement teams often receive vendor datasheets as PDFs and manually transfer values such as temperature, pressure, flow rate, product name, and manufacturer into existing Excel templates. This project automates the repetitive part of that workflow while preserving the customer's spreadsheet structure.

## Current V1 Scope

- Text-based PDF ingestion with PyMuPDF
- Rule-based field extraction using regular expressions
- Structured Python/JSON representation of extracted fields
- Context-aware field naming such as `temperature_min` vs. `temperature_max`
- Logical validation rules
- Explicit field-to-cell mapping
- Existing Excel template preservation with openpyxl
- Reproducible sample input, expected JSON, and automated tests

## Architecture

```text
Vendor PDF
    |
    v
PDF text extraction
    |
    v
Structured field parser
    |
    v
Validation rules
    |
    v
Field-to-cell mapping
    |
    v
Existing Excel template
    |
    v
Completed Excel workbook
```

The extraction layer never writes directly to Excel. Data is first converted to a structured representation, validated, and only then mapped to spreadsheet cells. This keeps the workflow easier to test, debug, and extend.

## Example
![Document-to-Excel Automation Workflow](assets/images/workflow-demo.png)
Input document:

```text
Product: Industrial Pump A12
Manufacturer: ABC Engineering
Minimum Temperature: 12 C
Maximum Temperature: 85 C
Operating Pressure: 4.5 bar
Design Pressure: 7.0 bar
Flow Rate: 120 m3/h
```

Structured result:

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

Excel mapping used by the demo:

| Structured field | Excel cell |
| --- | --- |
| `temperature_min` | `B2` |
| `temperature_max` | `C2` |
| `pressure_operating` | `B3` |
| `pressure_design` | `C3` |
| `flow_rate` | `B4` |
| `product` | `G2` |
| `manufacturer` | `G3` |

## Project Structure

```text
document-to-excel-automation/
├── main.py
├── src/
│   ├── extractor.py
│   ├── parser.py
│   ├── validator.py
│   └── excel_writer.py
├── examples/
│   ├── input/vendor_datasheet.pdf
│   ├── template/engineering_template.xlsx
│   └── output/expected_output.json
├── tests/
│   ├── test_parser.py
│   └── test_validator.py
├── requirements.txt
├── requirements-dev.txt
├── .gitignore
└── LICENSE
```

## Installation

Python 3.10+ is recommended.

```bash
python -m venv .venv
```

Windows:

```bash
.venv\Scripts\activate
```

macOS/Linux:

```bash
source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

## Run the Demo

```bash
python main.py examples/input/vendor_datasheet.pdf examples/template/engineering_template.xlsx -o examples/output/completed_template.xlsx
```

The command prints the extracted structured data and validation findings, then creates `examples/output/completed_template.xlsx`.

## Run Tests

```bash
pip install -r requirements-dev.txt
pytest
```

## Validation Examples

V1 includes simple engineering sanity checks. For example:

- minimum temperature must not exceed maximum temperature;
- operating pressure greater than design pressure is flagged;
- missing product/manufacturer metadata is flagged.

These rules are deliberately separated from extraction logic so that domain-specific validation can be expanded independently.

## Limitations

V1 is intentionally small and deterministic. It currently does not support:

- scanned/image-only PDFs;
- OCR;
- LLM-based semantic extraction;
- arbitrary vendor layouts and terminology;
- confidence scoring;
- human-review workflows;
- batch processing;
- cloud deployment.

## Roadmap

### V2 — Flexible Document Extraction

- OCR support for scanned documents
- LLM structured extraction
- schema validation
- terminology/synonym handling
- unit normalization

### V3 — Review and Reliability

- confidence scores
- human-review queue
- source-value traceability
- audit logging
- batch processing

### V4 — SaaS / Integration Layer

- FastAPI backend
- web upload interface
- reusable Excel template profiles
- PostgreSQL persistence
- API/Odoo integration

## Why This Project Matters

The goal is not simply to convert PDF text into Excel. The project explores a more reliable document-processing pipeline in which extracted values have explicit semantic meaning, pass through validation, and are mapped into an existing business template in a controlled way.

## License

MIT
## V2 Foundation — More Robust Extraction

The repository now includes a V2 foundation that keeps the original deterministic workflow but makes the extraction engine significantly more realistic:

- Multiple label variants for the same engineering field
- Unit normalization for temperature, pressure and flow
- Source-line traceability for every extracted field
- Field-level confidence scores
- Human-review status for uncertain values
- 10 variant datasheet fixtures used as regression tests
- Backward-compatible flat output for Excel generation

Example: `53.6 F`, `Minimum Temperature: 12 C`, and `Lower Temperature Limit: 12 C` can all map to the same canonical `temperature_min` field. Pressure values such as kPa, MPa and psi are normalized to bar.

> Current V2 foundation is still deterministic. The next milestone will connect an LLM extractor to the same structured output contract, allowing unseen labels and more complex document layouts without changing validation or Excel-generation layers.
