from src.llm_extractor import LLMProvider, StructuredLLMExtractor
from src.hybrid_extractor import HybridExtractor


class FakeProvider(LLMProvider):
    def extract(self, text: str):
        return {
            "temperature_min": {
                "value": 12.0,
                "unit": "C",
                "source_text": "Suitable for continuous service down to 12 degrees Celsius",
                "page": 2,
                "confidence": 0.94,
            },
            "pressure_design": {
                "value": 7.0,
                "unit": "bar",
                "source_text": "Rated for a maximum design pressure of 7 bar",
                "page": 2,
                "confidence": 0.88,
            },
        }


def test_structured_llm_output_contract():
    extractor = StructuredLLMExtractor(FakeProvider())
    result = extractor.extract("dummy")

    assert result.temperature_min.value == 12.0
    assert result.temperature_min.unit == "C"
    assert result.temperature_min.page == 2
    assert result.temperature_min.review_status == "accepted"

    assert result.pressure_design.value == 7.0
    assert result.pressure_design.review_status == "review"


def test_hybrid_uses_llm_for_missing_deterministic_fields():
    def deterministic_parser(_text):
        return {
            "product": "Pump X",
            "manufacturer": "ABC",
            "temperature_min": None,
            "temperature_max": 85.0,
            "pressure_operating": 4.5,
            "pressure_design": None,
            "flow_rate": 120.0,
        }

    llm = StructuredLLMExtractor(FakeProvider())
    hybrid = HybridExtractor(deterministic_parser, llm)

    result = hybrid.extract("unseen wording")

    assert result.product.value == "Pump X"
    assert result.temperature_max.value == 85.0

    assert result.temperature_min.value == 12.0
    assert result.temperature_min.source_text is not None

    assert result.pressure_design.value == 7.0
    assert result.pressure_design.review_status == "review"
