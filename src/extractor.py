from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import pymupdf


class OCRUnavailableError(RuntimeError):
    """Raised when a scanned page needs OCR but Tesseract is unavailable."""


@dataclass
class PDFTextExtraction:
    text: str
    mode: str
    total_pages: int
    ocr_pages: list[int]

    def to_dict(self) -> dict:
        return {
            "mode": self.mode,
            "total_pages": self.total_pages,
            "ocr_pages": self.ocr_pages,
            "ocr_used": bool(self.ocr_pages),
        }


def _candidate_tessdata_paths() -> list[Path]:
    candidates: list[Path] = []

    env_path = os.getenv("TESSDATA_PREFIX")
    if env_path:
        candidates.append(Path(env_path))

    # Common Windows locations for the UB Mannheim Tesseract build.
    program_files = os.getenv("ProgramFiles")
    if program_files:
        candidates.append(Path(program_files) / "Tesseract-OCR" / "tessdata")

    program_files_x86 = os.getenv("ProgramFiles(x86)")
    if program_files_x86:
        candidates.append(
            Path(program_files_x86) / "Tesseract-OCR" / "tessdata"
        )

    # Common Linux/macOS locations. These are harmless on Windows and make
    # the project more portable for deployment later.
    candidates.extend(
        [
            Path("/usr/share/tesseract-ocr/5/tessdata"),
            Path("/usr/share/tesseract-ocr/4.00/tessdata"),
            Path("/usr/local/share/tessdata"),
            Path("/opt/homebrew/share/tessdata"),
        ]
    )

    return candidates


def find_tessdata_path() -> str | None:
    for candidate in _candidate_tessdata_paths():
        if candidate.exists() and candidate.is_dir():
            return str(candidate)
    return None


def _ocr_page(page, *, language: str, dpi: int, tessdata: str | None) -> str:
    try:
        text_page = page.get_textpage_ocr(
            language=language,
            dpi=dpi,
            full=True,
            tessdata=tessdata,
        )
        return page.get_text("text", textpage=text_page)
    except Exception as exc:  # PyMuPDF exposes several Tesseract error types.
        raise OCRUnavailableError(
            "This PDF contains scanned/image-only pages and local OCR could "
            "not start. Install Tesseract OCR and restart the backend. On "
            "Windows, the recommended build installs to "
            "C:\\Program Files\\Tesseract-OCR."
        ) from exc


def extract_pdf_text(
    pdf_path: str,
    *,
    min_native_chars: int = 20,
    ocr_language: str = "eng",
    ocr_dpi: int = 200,
) -> PDFTextExtraction:
    """
    Extract text from a PDF, using local Tesseract OCR only for pages that do
    not contain enough selectable text.

    This keeps native PDFs fast and deterministic while adding a local,
    provider-free fallback for scanned/image-only documents.
    """
    doc = pymupdf.open(pdf_path)
    page_texts: list[str] = []
    ocr_pages: list[int] = []
    tessdata = find_tessdata_path()

    try:
        for page_index, page in enumerate(doc):
            native_text = page.get_text("text") or ""

            if len(native_text.strip()) >= min_native_chars:
                page_texts.append(native_text)
                continue

            ocr_text = _ocr_page(
                page,
                language=ocr_language,
                dpi=ocr_dpi,
                tessdata=tessdata,
            )
            page_texts.append(ocr_text or "")
            ocr_pages.append(page_index + 1)
    finally:
        doc.close()

    if ocr_pages and len(ocr_pages) == len(page_texts):
        mode = "ocr"
    elif ocr_pages:
        mode = "mixed"
    else:
        mode = "text"

    return PDFTextExtraction(
        text="\n".join(page_texts),
        mode=mode,
        total_pages=len(page_texts),
        ocr_pages=ocr_pages,
    )


def extract_text_from_pdf(pdf_path: str) -> str:
    """Backward-compatible helper returning only extracted text."""
    return extract_pdf_text(pdf_path).text
