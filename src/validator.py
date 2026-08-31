from __future__ import annotations


def validate(data: dict, evidence: dict | None = None) -> list[dict]:
    findings = []

    tmin, tmax = data.get("temperature_min"), data.get("temperature_max")
    if tmin is not None and tmax is not None and tmin > tmax:
        findings.append({
            "field": "temperature",
            "status": "error",
            "message": "Minimum temperature is greater than maximum temperature.",
        })

    operating, design = data.get("pressure_operating"), data.get("pressure_design")
    if operating is not None and design is not None and operating > design:
        findings.append({
            "field": "pressure",
            "status": "warning",
            "message": "Operating pressure is greater than design pressure.",
        })

    for field in ("product", "manufacturer"):
        if not data.get(field):
            findings.append({
                "field": field,
                "status": "warning",
                "message": f"Missing required metadata: {field}",
            })

    if evidence:
        for field_name, item in evidence.items():
            status = getattr(item, "review_status", None)
            confidence = getattr(item, "confidence", None)
            if status == "review":
                findings.append({
                    "field": field_name,
                    "status": "review",
                    "message": f"Field requires human review (confidence={confidence}).",
                })

    return findings
