import src.extractor as extractor


class FakeTextPage:
    pass


class FakePage:
    def __init__(self, native_text="", ocr_text="", ocr_error=None):
        self.native_text = native_text
        self.ocr_text = ocr_text
        self.ocr_error = ocr_error
        self.ocr_calls = 0

    def get_text(self, _kind, textpage=None):
        if textpage is not None:
            return self.ocr_text
        return self.native_text

    def get_textpage_ocr(self, **_kwargs):
        self.ocr_calls += 1
        if self.ocr_error:
            raise self.ocr_error
        return FakeTextPage()


class FakeDocument:
    def __init__(self, pages):
        self.pages = pages
        self.closed = False

    def __iter__(self):
        return iter(self.pages)

    def close(self):
        self.closed = True


def test_native_pdf_does_not_run_ocr(monkeypatch):
    page = FakePage(native_text="Minimum Temperature: 12 C")
    document = FakeDocument([page])
    monkeypatch.setattr(extractor.pymupdf, "open", lambda _path: document)

    result = extractor.extract_pdf_text("native.pdf")

    assert result.mode == "text"
    assert result.ocr_pages == []
    assert "Minimum Temperature" in result.text
    assert page.ocr_calls == 0
    assert document.closed


def test_scanned_pdf_uses_ocr(monkeypatch):
    page = FakePage(native_text="", ocr_text="Design Pressure: 7 bar")
    document = FakeDocument([page])
    monkeypatch.setattr(extractor.pymupdf, "open", lambda _path: document)
    monkeypatch.setattr(extractor, "find_tessdata_path", lambda: None)

    result = extractor.extract_pdf_text("scan.pdf")

    assert result.mode == "ocr"
    assert result.ocr_pages == [1]
    assert result.total_pages == 1
    assert "Design Pressure" in result.text
    assert page.ocr_calls == 1


def test_ocr_failure_returns_clear_setup_error(monkeypatch):
    page = FakePage(native_text="", ocr_error=RuntimeError("tesseract missing"))
    document = FakeDocument([page])
    monkeypatch.setattr(extractor.pymupdf, "open", lambda _path: document)

    try:
        extractor.extract_pdf_text("scan.pdf")
    except extractor.OCRUnavailableError as exc:
        assert "Install Tesseract OCR" in str(exc)
    else:
        raise AssertionError("OCRUnavailableError was not raised")
