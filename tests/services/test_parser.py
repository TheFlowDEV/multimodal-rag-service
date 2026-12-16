from io import BytesIO

import pymupdf
import pytest
from PIL import Image

from src.services.rag.parser import DocumentParser


def _make_png(width: int, height: int, color: tuple[int, int, int]) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (width, height), color=color).save(buf, format="PNG")
    return buf.getvalue()


def test_parse_pdf_extracts_text_and_filters_small_images() -> None:
    pdf_doc = pymupdf.open()
    page = pdf_doc.new_page()
    page.insert_text((72, 72), "Multimodal RAG architecture overview")
    page.insert_image(
        pymupdf.Rect(72, 120, 272, 320), stream=_make_png(128, 128, (10, 20, 30))
    )
    page.insert_image(
        pymupdf.Rect(300, 120, 320, 140), stream=_make_png(16, 16, (255, 0, 0))
    )
    pdf_bytes = pdf_doc.tobytes()
    pdf_doc.close()

    parsed = DocumentParser(min_image_size=64).parse(pdf_bytes, "report.pdf")

    assert len(parsed.pages) == 1
    assert parsed.pages[0].page_number == 1
    assert "Multimodal RAG architecture overview" in parsed.pages[0].text
    assert len(parsed.images) == 1
    assert parsed.images[0].page_number == 1


def test_parse_standalone_image() -> None:
    raw = _make_png(32, 32, (0, 128, 255))
    parsed = DocumentParser(min_image_size=64).parse(raw, "diagram.png")

    assert parsed.pages == []
    assert len(parsed.images) == 1
    assert parsed.images[0].page_number is None


def test_parse_markdown_text() -> None:
    parsed = DocumentParser().parse("# Заголовок\nТекст".encode(), "notes.md")

    assert len(parsed.pages) == 1
    assert parsed.pages[0].page_number is None
    assert "Заголовок" in parsed.pages[0].text
    assert parsed.images == []


def test_parse_unsupported_extension_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported file extension"):
        DocumentParser().parse(b"binary", "archive.zip")
