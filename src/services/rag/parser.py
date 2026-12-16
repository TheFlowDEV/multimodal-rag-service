from io import BytesIO
from pathlib import Path

import pymupdf
from PIL import Image, UnidentifiedImageError

from src.schemas.parser import ParsedDocument, ParsedImage, ParsedPage

SUPPORTED_IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".webp"})
SUPPORTED_TEXT_EXTENSIONS = frozenset({".txt", ".md"})


class DocumentParser:
    def __init__(self, min_image_size: int = 64) -> None:
        self._min_image_size = min_image_size

    def parse(self, data: bytes, filename: str) -> ParsedDocument:
        ext = Path(filename).suffix.lower()
        if ext == ".pdf":
            return self._parse_pdf(data)
        if ext in SUPPORTED_IMAGE_EXTENSIONS:
            return self._parse_image(data)
        if ext in SUPPORTED_TEXT_EXTENSIONS:
            return self._parse_text(data)
        raise ValueError(f"Unsupported file extension: '{ext or filename}'")

    def _parse_pdf(self, data: bytes) -> ParsedDocument:
        pages: list[ParsedPage] = []
        images: list[ParsedImage] = []
        seen_xrefs: set[int] = set()

        with pymupdf.open(stream=data, filetype="pdf") as doc:
            for page_idx, page in enumerate(doc, start=1):
                page_text = str(page.get_text("text")).strip()
                if page_text:
                    pages.append(ParsedPage(text=page_text, page_number=page_idx))

                for img_info in page.get_images(full=True):
                    xref = int(img_info[0])
                    if xref in seen_xrefs:
                        continue
                    seen_xrefs.add(xref)

                    extracted = doc.extract_image(xref)
                    raw_image = extracted.get("image")
                    if not isinstance(raw_image, bytes):
                        continue

                    png_bytes = self._normalize_image(raw_image)
                    if png_bytes is not None:
                        images.append(ParsedImage(data=png_bytes, page_number=page_idx))

        return ParsedDocument(pages=pages, images=images)

    def _parse_image(self, data: bytes) -> ParsedDocument:
        png_bytes = self._normalize_image(data, check_min_size=False)
        if png_bytes is None:
            raise ValueError("Failed to decode image")
        return ParsedDocument(
            pages=[],
            images=[ParsedImage(data=png_bytes, page_number=None)],
        )

    def _parse_text(self, data: bytes) -> ParsedDocument:
        text = data.decode("utf-8", errors="replace").strip()
        pages = [ParsedPage(text=text, page_number=None)] if text else []
        return ParsedDocument(pages=pages, images=[])

    def _normalize_image(
        self, raw_data: bytes, *, check_min_size: bool = True
    ) -> bytes | None:
        try:
            with Image.open(BytesIO(raw_data)) as img:
                if check_min_size and (
                    img.width < self._min_image_size
                    or img.height < self._min_image_size
                ):
                    return None
                rgb = img.convert("RGB")
                buffer = BytesIO()
                rgb.save(buffer, format="PNG")
                return buffer.getvalue()
        except (UnidentifiedImageError, OSError, ValueError):
            return None
