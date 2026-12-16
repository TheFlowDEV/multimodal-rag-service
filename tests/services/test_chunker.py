import pytest

from src.services.rag.chunker import chunk_text


def test_chunk_text_empty_or_whitespace() -> None:
    assert chunk_text("") == []
    assert chunk_text("   \n\t  ") == []


def test_chunk_text_short_returns_single_chunk() -> None:
    assert chunk_text("Привет, мир!", chunk_size=100, chunk_overlap=20) == [
        "Привет, мир!"
    ]


def test_chunk_text_splits_with_overlap() -> None:
    text = "Абзац первый с полезной информацией.\n\nАбзац второй продолжает мысль.\n\nАбзац третий завершает документ."
    chunks = chunk_text(text, chunk_size=50, chunk_overlap=10)

    assert len(chunks) >= 2
    assert all(len(c) <= 50 for c in chunks)
    assert "Абзац первый" in chunks[0]
    assert "Абзац третий" in chunks[-1]


@pytest.mark.parametrize(
    ("chunk_size", "chunk_overlap"),
    [(0, 0), (-10, 0), (100, -1), (100, 100), (100, 150)],
)
def test_chunk_text_invalid_params(chunk_size: int, chunk_overlap: int) -> None:
    with pytest.raises(ValueError):
        chunk_text("abc", chunk_size=chunk_size, chunk_overlap=chunk_overlap)
