from unittest.mock import MagicMock
from uuid import uuid4

from src.choices import VectorModality
from src.schemas.qdrant import RetrievedChunk
from src.services.rag.reranker import CrossEncoderReranker
from src.settings.reranker import RerankerSettings


def test_reranker_sorts_text_chunks_and_preserves_image_chunks() -> None:
    doc_id = uuid4()
    c_low = RetrievedChunk(
        document_id=doc_id,
        chunk_index=0,
        score=0.9,
        modality=VectorModality.TEXT,
        text="Нерелевантный текст",
        page_number=1,
    )
    c_high = RetrievedChunk(
        document_id=doc_id,
        chunk_index=1,
        score=0.5,
        modality=VectorModality.TEXT,
        text="Точный ответ про выручку",
        page_number=2,
    )
    c_mid = RetrievedChunk(
        document_id=doc_id,
        chunk_index=2,
        score=0.7,
        modality=VectorModality.TEXT,
        text="Частично полезный текст",
        page_number=3,
    )
    c_img = RetrievedChunk(
        document_id=doc_id,
        chunk_index=0,
        score=0.28,
        modality=VectorModality.IMAGE,
        image_s3_key="chats/1/docs/1/images/0.png",
        page_number=2,
    )
    reranker = CrossEncoderReranker(RerankerSettings(enabled=True, batch_size=8))
    mock_model = MagicMock()
    mock_model.rerank.return_value = [0.12, 0.97, 0.65]
    reranker.__dict__["model"] = mock_model

    result = reranker.rerank(
        "Какая выручка?",
        [c_low, c_high, c_mid, c_img],
        top_k=3,
        max_image_only=1,
    )

    assert len(result) == 3
    assert [r.chunk_index for r in result[:2]] == [1, 2]
    assert result[0].score == 0.97
    assert result[1].score == 0.65
    assert result[2] == c_img


def test_reranker_empty_input_returns_empty() -> None:
    reranker = CrossEncoderReranker()

    result = reranker.rerank("query", [], top_k=5)

    assert result == []
