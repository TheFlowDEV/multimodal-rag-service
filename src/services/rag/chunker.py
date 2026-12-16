import re

_SEPARATORS = ("\n\n", "\n", ". ", " ")


def chunk_text(
    text: str,
    chunk_size: int = 800,
    chunk_overlap: int = 150,
) -> list[str]:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be in [0, chunk_size)")

    normalized = re.sub(r"[ \t]+", " ", text).strip()
    if not normalized:
        return []
    if len(normalized) <= chunk_size:
        return [normalized]

    chunks: list[str] = []
    start = 0
    length = len(normalized)

    while start < length:
        end = min(start + chunk_size, length)
        if end < length:
            split_at = _find_split_point(normalized, start, end)
            if split_at > start:
                end = split_at

        chunk = normalized[start:end].strip()
        if chunk:
            chunks.append(chunk)

        if end >= length:
            break

        next_start = max(end - chunk_overlap, start + 1)
        start = next_start

    return chunks


def _find_split_point(text: str, start: int, end: int) -> int:
    min_split = start + (end - start) // 2
    for sep in _SEPARATORS:
        idx = text.rfind(sep, min_split, end)
        if idx != -1:
            return idx + len(sep)
    return end
