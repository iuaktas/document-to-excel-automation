from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from .schemas import CanonicalDocument, FieldEvidence


class LLMProvider(ABC):
    """
    Provider-neutral interface.

    A concrete OpenAI / Anthropic / local-model adapter can implement this
    later without changing validation or Excel-generation layers.
    """

    @abstractmethod
    def extract(self, text: str) -> dict[str, Any]:
        raise NotImplementedError


def _field_from_payload(payload: dict | None) -> FieldEvidence | None:
    if not payload:
        return None

    confidence = float(payload.get("confidence", 0.0))
    status = payload.get("review_status")
    if not status:
        status = "accepted" if confidence >= 0.90 else "review"

    return FieldEvidence(
        value=payload.get("value"),
        unit=payload.get("unit"),
        source_text=payload.get("source_text"),
        page=payload.get("page"),
        confidence=confidence,
        review_status=status,
    )


class StructuredLLMExtractor:
    """
    Converts a provider response into our canonical internal schema.

    Important architectural rule:
    the LLM never writes directly to Excel.
    """

    def __init__(self, provider: LLMProvider):
        self.provider = provider

    def extract(self, text: str) -> CanonicalDocument:
        payload = self.provider.extract(text)

        return CanonicalDocument(
            product=_field_from_payload(payload.get("product")),
            manufacturer=_field_from_payload(payload.get("manufacturer")),
            temperature_min=_field_from_payload(payload.get("temperature_min")),
            temperature_max=_field_from_payload(payload.get("temperature_max")),
            temperature_operating=_field_from_payload(payload.get("temperature_operating")),
            temperature_design=_field_from_payload(payload.get("temperature_design")),
            pressure_operating=_field_from_payload(payload.get("pressure_operating")),
            pressure_design=_field_from_payload(payload.get("pressure_design")),
            flow_rate=_field_from_payload(payload.get("flow_rate")),
        )
