import msgspec


class ParsedPage(msgspec.Struct, frozen=True, kw_only=True):
    text: str
    page_number: int | None = None


class ParsedImage(msgspec.Struct, frozen=True, kw_only=True):
    data: bytes
    page_number: int | None = None


class ParsedDocument(msgspec.Struct, frozen=True, kw_only=True):
    pages: list[ParsedPage]
    images: list[ParsedImage]
