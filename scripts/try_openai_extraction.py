from __future__ import annotations

import argparse
import json

from src.extractor import extract_text_from_pdf
from src.llm_extractor import StructuredLLMExtractor
from src.providers.openai_provider import OpenAIProvider


def main():
    parser = argparse.ArgumentParser(
        description="Run real structured LLM extraction on a text-based vendor PDF."
    )
    parser.add_argument("pdf")
    parser.add_argument("--model", default=None)
    args = parser.parse_args()

    text = extract_text_from_pdf(args.pdf)
    extractor = StructuredLLMExtractor(OpenAIProvider(model=args.model))
    result = extractor.extract(text)

    print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
