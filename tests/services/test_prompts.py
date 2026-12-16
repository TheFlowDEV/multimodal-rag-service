from uuid import uuid4

from src.choices import MessageRole, VectorModality
from src.schemas.qdrant import RetrievedChunk
from src.services.rag.prompts import (
    RAG_SYSTEM_PROMPT,
    build_rag_messages,
    format_context_prompt,
)


def test_format_context_prompt_includes_page_numbers() -> None:
    chunks = [
        RetrievedChunk(
            document_id=uuid4(),
            chunk_index=0,
            score=0.9,
            modality=VectorModality.TEXT,
            text="Пункт 1 договора",
            page_number=4,
        )
    ]

    formatted = format_context_prompt(question="Что в пункте 1?", chunks=chunks)

    assert "[Источник 1, стр. 4]" in formatted
    assert "Пункт 1 договора" in formatted
    assert "Что в пункте 1?" in formatted


def test_format_context_prompt_returns_question_when_no_text_chunks() -> None:
    assert format_context_prompt(question="Привет", chunks=[]) == "Привет"


def test_build_rag_messages_with_history_and_images() -> None:
    messages = build_rag_messages(
        history=[
            (MessageRole.USER, "Первый вопрос"),
            (MessageRole.ASSISTANT, ""),
            (MessageRole.ASSISTANT, "Первый ответ"),
        ],
        question="Поясни график",
        chunks=[],
        image_data_urls=["data:image/png;base64,AAAA"],
    )

    assert messages[0] == {"role": "system", "content": RAG_SYSTEM_PROMPT}
    assert messages[1] == {"role": "user", "content": "Первый вопрос"}
    assert messages[2] == {"role": "assistant", "content": "Первый ответ"}
    assert messages[3]["role"] == "user"
    content = messages[3]["content"]
    assert isinstance(content, list)
    assert content[0] == {"type": "text", "text": "Поясни график"}
    assert content[1] == {
        "type": "image_url",
        "image_url": {"url": "data:image/png;base64,AAAA"},
    }
