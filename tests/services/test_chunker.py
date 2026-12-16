import pytest

from src.services.rag.chunker import chunk_text


@pytest.mark.parametrize("raw_text", ["", "   \n\t  "])
def test_chunk_text_empty_or_whitespace_returns_empty(raw_text: str) -> None:
    result = chunk_text(raw_text)

    assert result == []


def test_chunk_text_short_returns_single_chunk() -> None:
    text = "Привет, мир!"

    result = chunk_text(text, chunk_size=100, chunk_overlap=20)

    assert result == ["Привет, мир!"]


def test_chunk_text_splits_without_cutting_words() -> None:
    text = (
        "Выполнить нагрузочную проверку и описать мобильный прогон.\n\n"
        "Пояснить назначение подрядчика по геозоне и дополнить фрагментом таблицы.\n\n"
        "Показать аналитику на слайде 11 и проверить все требования."
    )

    chunks = chunk_text(text, chunk_size=75, chunk_overlap=20)

    assert len(chunks) >= 2
    assert all(len(c) <= 75 for c in chunks)
    words = set(text.replace(".", "").split())
    for chunk in chunks:
        first_word = chunk.split()[0].rstrip(".,;!?")
        assert first_word in words


@pytest.mark.parametrize(
    ("chunk_size", "chunk_overlap"),
    [(0, 0), (-10, 0), (100, -1), (100, 100), (100, 150)],
)
def test_chunk_text_invalid_params_raises(chunk_size: int, chunk_overlap: int) -> None:
    text = "abc"

    with pytest.raises(ValueError):
        chunk_text(text, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
