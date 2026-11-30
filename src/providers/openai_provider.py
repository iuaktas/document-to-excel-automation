from __future__ import annotations

import json
import os

from openai import OpenAI

from src.llm_extractor import LLMProvider
from src.providers.openai_schema import EXTRACTION_JSON_SCHEMA


SYSTEM_PROMPT = """
You extract engineering data from vendor datasheets.

Return only facts supported by the supplied document text.
Do not invent missing values.

Canonical meanings:
- temperature_min: minimum/lower allowable temperature
- temperature_max: maximum/upper allowable temperature
- temperature_operating: normal/working/operating temperature
- temperature_design: design-rated temperature
- pressure_operating: normal/working/operating pressure
- pressure_design: design/rated/maximum allowable pressure
- flow_rate: stated flow/capacity value

For every extracted field:
- preserve a short exact source_text excerpt from the document;
- provide the unit as written when available;
- confidence must represent confidence in the semantic mapping, not merely OCR quality;
- use review_status="review" when wording is ambiguous or confidence is below 0.90;
- use null for fields not supported by the document.

Never infer a technical value solely because another value seems likely.
""".strip()


class OpenAIProvider(LLMProvider):
    def __init__(self, model: str | None = None):
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError(
                "OPENAI_API_KEY is not set. "
                "Set it in your shell or .env-loading mechanism; never commit the key."
            )

        self.client = OpenAI(api_key=api_key)
        self.model = model or os.getenv("OPENAI_MODEL", "gpt-5.6-luna")

    def extract(self, text: str) -> dict:
        response = self.client.responses.create(
            model=self.model,
            input=[
                {
                    "role": "system",
                    "content": [{"type": "input_text", "text": SYSTEM_PROMPT}],
                },
                {
                    "role": "user",
                    "content": [{"type": "input_text", "text": text}],
                },
            ],
            text={
                "format": {
                    "type": "json_schema",
                    "name": "vendor_datasheet_extraction",
                    "strict": True,
                    "schema": EXTRACTION_JSON_SCHEMA,
                }
            },
        )

        if not response.output_text:
            raise RuntimeError("The model returned no structured output.")

        return json.loads(response.output_text)
