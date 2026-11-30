from __future__ import annotations

from .schemas import CanonicalDocument, FieldEvidence


def _legacy_to_canonical(legacy_data: dict) -> CanonicalDocument:
    """
    Adapter for the existing deterministic parser.
    Values from the rule engine get deterministic confidence.
    """
    def ev(field: str, unit: str | None = None):
        value = legacy_data.get(field)
        if value is None:
            return None
        return FieldEvidence(
            value=value,
            unit=unit,
            source_text=None,
            page=None,
            confidence=1.0,
            review_status="accepted",
        )

    def text_ev(field: str):
        value = legacy_data.get(field)
        if value is None:
            return None
        return FieldEvidence(
            value=value,
            confidence=1.0,
            review_status="accepted",
        )

    return CanonicalDocument(
        product=text_ev("product"),
        manufacturer=text_ev("manufacturer"),
        temperature_min=ev("temperature_min", "C"),
        temperature_max=ev("temperature_max", "C"),
        pressure_operating=ev("pressure_operating", "bar"),
        pressure_design=ev("pressure_design", "bar"),
        flow_rate=ev("flow_rate", "m3/h"),
    )


class HybridExtractor:
    """
    Strategy:
    1. Try deterministic parser first.
    2. If important fields are missing, ask the LLM extractor.
    3. Prefer deterministic values when both exist.
    """

    IMPORTANT_FIELDS = (
        "temperature_min",
        "temperature_max",
        "pressure_operating",
        "pressure_design",
    )

    def __init__(self, deterministic_parser, llm_extractor=None):
        self.deterministic_parser = deterministic_parser
        self.llm_extractor = llm_extractor

    def extract(self, text: str) -> CanonicalDocument:
        legacy = self.deterministic_parser(text)
        if hasattr(legacy, "to_dict"):
            legacy = legacy.to_dict()

        deterministic = _legacy_to_canonical(legacy)

        missing = [
            field for field in self.IMPORTANT_FIELDS
            if getattr(deterministic, field) is None
        ]

        if not missing or self.llm_extractor is None:
            return deterministic

        llm_result = self.llm_extractor.extract(text)

        for field_name in deterministic.__dict__:
            if getattr(deterministic, field_name) is None:
                setattr(
                    deterministic,
                    field_name,
                    getattr(llm_result, field_name),
                )

        return deterministic
