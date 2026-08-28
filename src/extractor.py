import fitz

def extract_text_from_pdf(pdf_path: str) -> str:
    """Extract text from a text-based PDF. OCR is out of scope in V1."""
    doc = fitz.open(pdf_path)
    return "\n".join(page.get_text("text") for page in doc)
