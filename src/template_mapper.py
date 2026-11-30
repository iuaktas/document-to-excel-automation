from __future__ import annotations

import re
from copy import copy
from dataclasses import dataclass
from datetime import date, datetime, time
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from openpyxl.cell.cell import Cell
from openpyxl.utils import get_column_letter


CANONICAL_FIELDS = (
    "product",
    "manufacturer",
    "temperature_min",
    "temperature_max",
    "pressure_operating",
    "pressure_design",
    "flow_rate",
)


NUMERIC_FIELDS = {
    "temperature_min",
    "temperature_max",
    "pressure_operating",
    "pressure_design",
    "flow_rate",
}


def _column_width(ws, column_letter: str) -> float:
    width = ws.column_dimensions[column_letter].width
    return float(width if width is not None else 8.43)


def _display_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _recommended_width(field: str, value: Any) -> float:
    text = _display_text(value)
    if field in NUMERIC_FIELDS:
        return max(10.0, min(18.0, len(text) + 4.0))
    return max(14.0, min(42.0, len(text) + 3.0))


def _format_rounds_decimal(number_format: str, value: Any) -> bool:
    if not isinstance(value, float) or value.is_integer():
        return False

    fmt = (number_format or "General").strip()
    if not fmt or fmt.lower() == "general":
        return False

    # Work with the positive-number section and remove literal/bracketed parts.
    fmt = fmt.split(";", 1)[0]
    fmt = re.sub(r'"[^"]*"', '', fmt)
    fmt = re.sub(r'\[[^\]]*\]', '', fmt)
    fmt = re.sub(r'\\.', '', fmt)

    placeholder = re.search(r"[0#?]", fmt)
    if not placeholder:
        return False

    # Excel format codes use a dot as the decimal separator even when the UI
    # displays commas for locales such as Turkish.
    return "." not in fmt


def _merged_range_for_cell(ws, coordinate: str):
    for merged_range in ws.merged_cells.ranges:
        if coordinate in merged_range:
            return merged_range
    return None


def diagnose_template_mapping(
    template_path: str | Path,
    data: dict[str, Any],
    mapping: dict[str, str],
) -> dict[str, Any]:
    """Inspect mapped cells for display/safety risks before export.

    Diagnostics never mutate the uploaded workbook. They explain what may look
    wrong in Excel and which warnings can be fixed safely in the generated copy.
    """
    wb = load_workbook(template_path, data_only=False, read_only=False)
    fields: dict[str, dict[str, Any]] = {}
    all_issues: list[dict[str, Any]] = []

    if not isinstance(mapping, dict):
        raise ValueError("Mapping must be an object of canonical field → Excel cell.")

    for field in CANONICAL_FIELDS:
        reference = mapping.get(field)
        if not reference:
            continue

        field_result: dict[str, Any] = {
            "field": field,
            "target": reference,
            "issues": [],
        }
        fields[field] = field_result

        try:
            sheet_name, coordinate = parse_target_reference(reference)
        except ValueError as exc:
            issue = {
                "code": "invalid_target",
                "severity": "error",
                "message": str(exc),
                "fixable": False,
            }
            field_result["issues"].append(issue)
            all_issues.append({"field": field, **issue})
            continue

        if sheet_name not in wb.sheetnames:
            issue = {
                "code": "missing_sheet",
                "severity": "error",
                "message": f"Sheet {sheet_name!r} does not exist in the workbook.",
                "fixable": False,
            }
            field_result["issues"].append(issue)
            all_issues.append({"field": field, **issue})
            continue

        ws = wb[sheet_name]
        cell = ws[coordinate]
        value = data.get(field)
        column_letter = get_column_letter(cell.column)
        width = _column_width(ws, column_letter)
        recommended_width = _recommended_width(field, value)
        merged_range = _merged_range_for_cell(ws, coordinate)

        field_result.update(
            {
                "sheet": sheet_name,
                "cell": coordinate,
                "value": _json_safe(value),
                "number_format": cell.number_format or "General",
                "column_width": round(width, 2),
                "recommended_width": round(recommended_width, 2),
                "wrap_text": bool(cell.alignment.wrap_text),
                "merged_range": str(merged_range) if merged_range else None,
                "formula": _is_formula(cell),
            }
        )

        def add_issue(code, severity, message, fixable, fix_description=None):
            issue = {
                "code": code,
                "severity": severity,
                "message": message,
                "fixable": bool(fixable),
            }
            if fix_description:
                issue["fix_description"] = fix_description
            field_result["issues"].append(issue)
            all_issues.append({"field": field, **issue})

        if _is_formula(cell):
            add_issue(
                "formula_cell",
                "error",
                f"{sheet_name}!{coordinate} contains a formula and is protected from overwrite.",
                False,
            )

        if merged_range:
            anchor = ws.cell(merged_range.min_row, merged_range.min_col).coordinate
            if coordinate != anchor:
                add_issue(
                    "merged_non_anchor",
                    "error",
                    f"{sheet_name}!{coordinate} is inside merged range {merged_range}; map to its anchor {anchor} instead.",
                    False,
                )
            else:
                add_issue(
                    "merged_anchor",
                    "info",
                    f"{sheet_name}!{coordinate} is the anchor of merged range {merged_range}.",
                    False,
                )

        if value not in (None, "") and width + 0.25 < recommended_width:
            add_issue(
                "narrow_column",
                "warning",
                (
                    f"Column {column_letter} is only {width:.1f} wide; the value "
                    f"{_display_text(value)!r} may be clipped, wrapped, or rounded in Excel."
                ),
                True,
                f"Widen column {column_letter} to about {recommended_width:.0f} in the generated copy.",
            )

        if field in NUMERIC_FIELDS and _format_rounds_decimal(cell.number_format, value):
            add_issue(
                "decimal_display",
                "warning",
                (
                    f"{sheet_name}!{coordinate} uses number format {cell.number_format!r}, "
                    f"which can display decimal value {_display_text(value)} as a rounded integer."
                ),
                True,
                "Use General number formatting in the generated copy.",
            )

        if (
            field not in NUMERIC_FIELDS
            and value not in (None, "")
            and cell.alignment.wrap_text
            and width + 0.25 < recommended_width
        ):
            add_issue(
                "wrapped_text",
                "warning",
                (
                    f"{sheet_name}!{coordinate} has Wrap Text enabled in a narrow column; "
                    "long text may break across many lines."
                ),
                True,
                "Widen the column and disable Wrap Text for this mapped output cell.",
            )

    severity_counts = {
        severity: sum(1 for item in all_issues if item["severity"] == severity)
        for severity in ("error", "warning", "info")
    }

    return {
        "fields": fields,
        "issues": all_issues,
        "issue_count": len(all_issues),
        "error_count": severity_counts["error"],
        "warning_count": severity_counts["warning"],
        "info_count": severity_counts["info"],
        "safe_fix_count": sum(1 for item in all_issues if item.get("fixable")),
        "can_export": severity_counts["error"] == 0,
    }


def _apply_safe_display_fix(ws, cell: Cell, field: str, value: Any) -> None:
    """Apply minimal display-only changes to the generated workbook copy."""
    recommended_width = _recommended_width(field, value)
    column_letter = cell.column_letter
    current_width = _column_width(ws, column_letter)
    if current_width < recommended_width:
        ws.column_dimensions[column_letter].width = recommended_width

    if field in NUMERIC_FIELDS:
        # General preserves decimals while letting Excel render locale-specific
        # separators (e.g. 4,5 in Turkish Excel).
        cell.number_format = "General"
    elif cell.alignment.wrap_text and current_width < recommended_width:
        alignment = copy(cell.alignment)
        alignment.wrap_text = False
        cell.alignment = alignment


FIELD_SPECS: dict[str, dict[str, Any]] = {
    "product": {
        "aliases": ("product", "product name", "model", "equipment", "item"),
        "family": None,
        "roles": (),
    },
    "manufacturer": {
        "aliases": ("manufacturer", "vendor", "supplier", "maker"),
        "family": None,
        "roles": (),
    },
    "temperature_min": {
        "aliases": (
            "minimum temperature",
            "min temperature",
            "min temp",
            "temperature min",
            "temperature minimum",
            "lower temperature",
            "lower temperature limit",
        ),
        "family": "temperature",
        "roles": ("min", "minimum", "lower"),
    },
    "temperature_max": {
        "aliases": (
            "maximum temperature",
            "max temperature",
            "max temp",
            "temperature max",
            "temperature maximum",
            "upper temperature",
            "upper temperature limit",
        ),
        "family": "temperature",
        "roles": ("max", "maximum", "upper"),
    },
    "pressure_operating": {
        "aliases": (
            "operating pressure",
            "working pressure",
            "normal pressure",
            "pressure operating",
        ),
        "family": "pressure",
        # "min" is a compatibility fallback for the starter engineering
        # template, whose first pressure slot is historically labelled Min.
        "roles": ("operating", "working", "normal", "min", "minimum"),
    },
    "pressure_design": {
        "aliases": (
            "design pressure",
            "rated pressure",
            "maximum allowable pressure",
            "pressure design",
        ),
        "family": "pressure",
        # "max" is a compatibility fallback for the starter template.
        "roles": ("design", "rated", "max", "maximum"),
    },
    "flow_rate": {
        "aliases": ("flow rate", "rated flow", "flow", "capacity"),
        "family": None,
        "roles": (),
    },
}

_CELL_REF_RE = re.compile(r"^[A-Z]{1,3}[1-9][0-9]*$")


@dataclass(frozen=True)
class MappingCandidate:
    field: str
    target: str
    sheet: str
    cell: str
    confidence: float
    reason: str
    current_value: Any = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "field": self.field,
            "target": self.target,
            "sheet": self.sheet,
            "cell": self.cell,
            "confidence": round(self.confidence, 2),
            "reason": self.reason,
            "current_value": _json_safe(self.current_value),
        }


def _normalize(value: Any) -> str:
    text = str(value or "").strip().lower()
    text = text.replace("_", " ").replace("-", " ")
    text = re.sub(r"[^a-z0-9°%]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _json_safe(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    return str(value)


def _is_formula(cell: Cell) -> bool:
    return cell.data_type == "f" or (
        isinstance(cell.value, str) and cell.value.startswith("=")
    )


def _target_ref(sheet_name: str, coordinate: str) -> str:
    # Excel quotes sheet names that contain spaces or punctuation. Keep the
    # API/UI representation readable but unambiguous.
    escaped = sheet_name.replace("'", "''")
    return f"'{escaped}'!{coordinate}"


def _candidate_for_adjacent_cell(
    ws,
    field: str,
    label_cell: Cell,
    confidence: float,
    reason: str,
) -> MappingCandidate | None:
    if label_cell.column >= ws.max_column + 25:
        return None

    target = ws.cell(label_cell.row, label_cell.column + 1)
    if _is_formula(target):
        return None

    return MappingCandidate(
        field=field,
        target=_target_ref(ws.title, target.coordinate),
        sheet=ws.title,
        cell=target.coordinate,
        confidence=confidence,
        reason=reason,
        current_value=target.value,
    )


def _direct_label_candidates(ws, field: str) -> list[MappingCandidate]:
    spec = FIELD_SPECS[field]
    aliases = tuple(_normalize(alias) for alias in spec["aliases"])
    candidates: list[MappingCandidate] = []

    for row in ws.iter_rows():
        for cell in row:
            if not isinstance(cell.value, str):
                continue

            normalized = _normalize(cell.value)
            if not normalized:
                continue

            exact_alias = next((a for a in aliases if normalized == a), None)
            contains_alias = next(
                (
                    a
                    for a in aliases
                    if len(a) >= 4 and a in normalized
                ),
                None,
            )

            if exact_alias:
                candidate = _candidate_for_adjacent_cell(
                    ws,
                    field,
                    cell,
                    0.98,
                    f'Matched label "{cell.value}" and selected the adjacent cell.',
                )
            elif contains_alias:
                candidate = _candidate_for_adjacent_cell(
                    ws,
                    field,
                    cell,
                    0.91,
                    f'Near-match label "{cell.value}" and selected the adjacent cell.',
                )
            else:
                candidate = None

            if candidate:
                candidates.append(candidate)

    return candidates


def _grid_candidates(ws, field: str) -> list[MappingCandidate]:
    """Find row-label / column-header intersections for grouped engineering data."""
    spec = FIELD_SPECS[field]
    family = _normalize(spec.get("family"))
    role_aliases = tuple(_normalize(role) for role in spec.get("roles") or ())

    if not family or not role_aliases:
        return []

    candidates: list[MappingCandidate] = []
    family_cells: list[Cell] = []

    for row in ws.iter_rows():
        for cell in row:
            if not isinstance(cell.value, str):
                continue
            normalized = _normalize(cell.value)
            if normalized == family or family in normalized:
                family_cells.append(cell)

    for family_cell in family_cells:
        # Most technical sheets keep the role headers in the few rows above the
        # attribute row. Looking at up to 8 rows keeps the heuristic local.
        start_row = max(1, family_cell.row - 8)
        for header_row in range(start_row, family_cell.row):
            for column in range(1, min(ws.max_column, 80) + 1):
                header = ws.cell(header_row, column)
                if not isinstance(header.value, str):
                    continue

                header_norm = _normalize(header.value)
                matched_role = next(
                    (
                        role
                        for role in role_aliases
                        if header_norm == role
                        or (len(role) >= 4 and role in header_norm)
                    ),
                    None,
                )
                if not matched_role:
                    continue

                target = ws.cell(family_cell.row, column)
                if target.coordinate == family_cell.coordinate or _is_formula(target):
                    continue

                semantic_role = matched_role not in {"min", "minimum", "max", "maximum"}
                score = 0.94 if semantic_role else 0.82
                candidates.append(
                    MappingCandidate(
                        field=field,
                        target=_target_ref(ws.title, target.coordinate),
                        sheet=ws.title,
                        cell=target.coordinate,
                        confidence=score,
                        reason=(
                            f'Intersected row label "{family_cell.value}" with '
                            f'column header "{header.value}".'
                        ),
                        current_value=target.value,
                    )
                )

    return candidates


def _dedupe_candidates(candidates: list[MappingCandidate]) -> list[MappingCandidate]:
    best_by_target: dict[str, MappingCandidate] = {}
    for candidate in candidates:
        existing = best_by_target.get(candidate.target)
        if existing is None or candidate.confidence > existing.confidence:
            best_by_target[candidate.target] = candidate

    return sorted(
        best_by_target.values(),
        key=lambda item: item.confidence,
        reverse=True,
    )


def analyze_template(template_path: str | Path) -> dict[str, Any]:
    """Inspect an .xlsx workbook and propose safe field-to-cell mappings."""
    path = Path(template_path)
    wb = load_workbook(path, data_only=False, read_only=False)

    suggestions: dict[str, dict[str, Any] | None] = {}
    candidates_by_field: dict[str, list[dict[str, Any]]] = {}

    for field in CANONICAL_FIELDS:
        field_candidates: list[MappingCandidate] = []
        for ws in wb.worksheets:
            field_candidates.extend(_direct_label_candidates(ws, field))
            field_candidates.extend(_grid_candidates(ws, field))

        ranked = _dedupe_candidates(field_candidates)[:5]
        candidates_by_field[field] = [item.to_dict() for item in ranked]
        suggestions[field] = ranked[0].to_dict() if ranked else None

    sheet_summaries = []
    for ws in wb.worksheets:
        preview = []
        for row in ws.iter_rows(
            min_row=1,
            max_row=min(ws.max_row, 120),
            min_col=1,
            max_col=min(ws.max_column, 50),
        ):
            for cell in row:
                if cell.value is None:
                    continue
                preview.append(
                    {
                        "cell": cell.coordinate,
                        "value": _json_safe(cell.value),
                        "formula": _is_formula(cell),
                    }
                )
                if len(preview) >= 80:
                    break
            if len(preview) >= 80:
                break

        sheet_summaries.append(
            {
                "name": ws.title,
                "max_row": ws.max_row,
                "max_column": ws.max_column,
                "last_column": get_column_letter(max(ws.max_column, 1)),
                "preview": preview,
            }
        )

    return {
        "filename": path.name,
        "sheets": sheet_summaries,
        "suggestions": suggestions,
        "candidates": candidates_by_field,
        "mapped_count": sum(1 for value in suggestions.values() if value),
        "field_count": len(CANONICAL_FIELDS),
    }


def parse_target_reference(reference: str) -> tuple[str, str]:
    if not isinstance(reference, str) or "!" not in reference:
        raise ValueError(
            f"Invalid mapping target {reference!r}. Expected format: Sheet!A1"
        )

    sheet_name, coordinate = reference.rsplit("!", 1)
    sheet_name = sheet_name.strip()
    coordinate = coordinate.strip().upper().replace("$", "")

    if sheet_name.startswith("'") and sheet_name.endswith("'"):
        sheet_name = sheet_name[1:-1].replace("''", "'")

    if not sheet_name or not _CELL_REF_RE.match(coordinate):
        raise ValueError(
            f"Invalid mapping target {reference!r}. Expected format: Sheet!A1"
        )

    return sheet_name, coordinate


def validate_mapping(wb, mapping: dict[str, str]) -> dict[str, tuple[str, str]]:
    if not isinstance(mapping, dict):
        raise ValueError("Mapping must be an object of canonical field → Excel cell.")

    parsed: dict[str, tuple[str, str]] = {}
    for field, reference in mapping.items():
        if field not in CANONICAL_FIELDS:
            raise ValueError(f"Unknown canonical field in mapping: {field}")
        if reference in (None, ""):
            continue

        sheet_name, coordinate = parse_target_reference(reference)
        if sheet_name not in wb.sheetnames:
            raise ValueError(
                f"Mapping for {field} references missing sheet: {sheet_name}"
            )

        target = wb[sheet_name][coordinate]
        if _is_formula(target):
            raise ValueError(
                f"Mapping for {field} points to formula cell "
                f"{sheet_name}!{coordinate}; formula cells are protected."
            )

        merged_range = _merged_range_for_cell(wb[sheet_name], coordinate)
        if merged_range:
            anchor = wb[sheet_name].cell(merged_range.min_row, merged_range.min_col).coordinate
            if coordinate != anchor:
                raise ValueError(
                    f"Mapping for {field} points inside merged range {merged_range}; "
                    f"use the anchor cell {sheet_name}!{anchor}."
                )

        parsed[field] = (sheet_name, coordinate)

    return parsed


def fill_template_with_mapping(
    template_path: str | Path,
    output_path: str | Path,
    data: dict[str, Any],
    mapping: dict[str, str],
    *,
    apply_safe_display_fixes: bool = False,
) -> None:
    """Write reviewed canonical values into user-selected cells.

    By default the customer's formatting is preserved exactly. When
    ``apply_safe_display_fixes`` is enabled, only the generated output copy is
    adjusted to avoid clipping/rounding in the mapped cells.
    """
    wb = load_workbook(template_path, data_only=False)
    parsed_mapping = validate_mapping(wb, mapping)

    if not parsed_mapping:
        raise ValueError("At least one Excel field mapping is required.")

    for field, (sheet_name, coordinate) in parsed_mapping.items():
        value = data.get(field)
        if value is None or value == "":
            continue
        ws = wb[sheet_name]
        cell = ws[coordinate]
        cell.value = value
        if apply_safe_display_fixes:
            _apply_safe_display_fix(ws, cell, field, value)

    wb.save(output_path)
