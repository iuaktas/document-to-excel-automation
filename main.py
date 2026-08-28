import argparse
import json
from src.extractor import extract_text_from_pdf
from src.parser import parse_vendor_text
from src.validator import validate
from src.excel_writer import fill_template

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("template")
    ap.add_argument("-o", "--output", default="output.xlsx")
    args = ap.parse_args()

    text = extract_text_from_pdf(args.pdf)
    data = parse_vendor_text(text).to_dict()
    findings = validate(data)

    print("--- EXTRACTED DATA ---")
    print(json.dumps(data, indent=2, ensure_ascii=False))
    print("\n--- VALIDATION ---")
    print(json.dumps(findings, indent=2, ensure_ascii=False) if findings else "No blocking validation issues.")

    fill_template(args.template, args.output, data)
    print(f"\nExcel created: {args.output}")

if __name__ == "__main__":
    main()
