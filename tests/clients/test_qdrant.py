from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4, uuid5

import pytest
from qdrant_client import models

from src.choices import VectorModality
from src.clients.qdrant import QdrantStore
from src.schemas.qdrant import ChunkToUpsert, RetrievedChunk


@pytest.fixture
def mock_qdrant_client() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def qdrant_store(mock_qdrant_client: AsyncMock) -> QdrantStore:
    return QdrantStore(
        client=mock_qdrant_client,
        collection="test-collection",
        text_vector_size=384,
        image_vector_size=512,
    )


async def test_ensure_collection_creates_named_vectors_and_indexes(
    qdrant_store: QdrantStore, mock_qdrant_client: AsyncMock
) -> None:
    mock_qdrant_client.collection_exists.return_value = False

    await qdrant_store.ensure_collection()

    mock_qdrant_client.create_collection.assert_awaited_once()
    call_kwargs = mock_qdrant_client.create_collection.call_args.kwargs
    assert call_kwargs["collection_name"] == "test-collection"
    vectors_config = call_kwargs["vectors_config"]
    assert vectors_config[VectorModality.TEXT.value].size == 384
    assert vectors_config[VectorModality.IMAGE.value].size == 512

    indexed_fields = [
        call.kwargs["field_name"]
        for call in mock_qdrant_client.create_payload_index.await_args_list
    ]
    assert indexed_fields == ["chat_id", "document_id", "modality"]


async def test_ensure_collection_skips_when_already_exists(
    qdrant_store: QdrantStore, mock_qdrant_client: AsyncMock
) -> None:
    mock_qdrant_client.collection_exists.return_value = True

    await qdrant_store.ensure_collection()

    mock_qdrant_client.create_collection.assert_not_awaited()
    mock_qdrant_client.create_payload_index.assert_not_awaited()


async def test_upsert_chunks_supports_text_image_and_hybrid_vectors(
    qdrant_store: QdrantStore, mock_qdrant_client: AsyncMock
) -> None:
    chat_id = uuid4()
    document_id = uuid4()
    chunks = [
        ChunkToUpsert(
            chunk_index=0,
            modality=VectorModality.TEXT,
            text="Закон о защите прав потребителей",
            page_number=1,
            text_vector=[0.1, 0.2],
        ),
        ChunkToUpsert(
            chunk_index=0,
            modality=VectorModality.IMAGE,
            text="График выручки за 2026 год",
            image_s3_key="chats/1/doc/page_2_img_0.png",
            page_number=2,
            text_vector=[0.3, 0.4],
            image_vector=[0.5, 0.6],
        ),
    ]

    await qdrant_store.upsert_chunks(chat_id, document_id, chunks)

    mock_qdrant_client.upsert.assert_awaited_once()
    points = mock_qdrant_client.upsert.call_args.kwargs["points"]
    assert len(points) == 2

    text_point, image_point = points
    assert text_point.id == str(uuid5(document_id, "text:0"))
    assert image_point.id == str(uuid5(document_id, "image:0"))
    assert text_point.id != image_point.id
    assert text_point.vector == {"text": [0.1, 0.2]}
    assert image_point.vector == {"text": [0.3, 0.4], "image": [0.5, 0.6]}
    assert image_point.payload["image_s3_key"] == "chats/1/doc/page_2_img_0.png"
    assert image_point.payload["page_number"] == 2
    assert image_point.payload["modality"] == "image"


async def test_upsert_chunks_empty_is_noop(
    qdrant_store: QdrantStore, mock_qdrant_client: AsyncMock
) -> None:
    chat_id = uuid4()
    document_id = uuid4()

    await qdrant_store.upsert_chunks(chat_id, document_id, [])

    mock_qdrant_client.upsert.assert_not_awaited()


async def test_upsert_chunks_raises_without_vectors(qdrant_store: QdrantStore) -> None:
    chunk = ChunkToUpsert(chunk_index=0, modality=VectorModality.TEXT, text="no vector")

    with pytest.raises(ValueError, match="must have at least one vector"):
        await qdrant_store.upsert_chunks(uuid4(), uuid4(), [chunk])


async def test_search_single_vector_returns_retrieved_chunks_with_metadata(
    qdrant_store: QdrantStore, mock_qdrant_client: AsyncMock
) -> None:
    chat_id = uuid4()
    document_id = uuid4()
    scored_point = MagicMock(
        score=0.91,
        payload={
            "chat_id": str(chat_id),
            "document_id": str(document_id),
            "chunk_index": 3,
            "modality": "image",
            "text": "Схема архитектуры",
            "image_s3_key": "docs/arch.png",
            "page_number": 5,
        },
    )
    mock_qdrant_client.query_points.return_value = MagicMock(points=[scored_point])

    results = await qdrant_store.search(
        chat_id=chat_id,
        vectors={VectorModality.IMAGE: [0.1, 0.2]},
        limit=3,
        modality=VectorModality.IMAGE,
    )

    assert results == [
        RetrievedChunk(
            document_id=document_id,
            chunk_index=3,
            score=0.91,
            modality=VectorModality.IMAGE,
            text="Схема архитектуры",
            image_s3_key="docs/arch.png",
            page_number=5,
        )
    ]
    call_kwargs = mock_qdrant_client.query_points.call_args.kwargs
    assert call_kwargs["using"] == "image"
    assert call_kwargs["query"] == [0.1, 0.2]
    assert len(call_kwargs["query_filter"].must) == 2


async def test_search_multiple_vectors_uses_rrf_prefetch(
    qdrant_store: QdrantStore, mock_qdrant_client: AsyncMock
) -> None:
    chat_id = uuid4()
    document_id = uuid4()
    scored_point = MagicMock(
        score=0.5,
        payload={
            "document_id": str(document_id),
            "chunk_index": 1,
            "modality": "text",
            "text": "Ответ из документа",
            "image_s3_key": None,
            "page_number": 1,
        },
    )
    mock_qdrant_client.query_points.return_value = MagicMock(points=[scored_point])

    results = await qdrant_store.search(
        chat_id=chat_id,
        vectors={
            VectorModality.TEXT: [0.1, 0.2],
            VectorModality.IMAGE: [0.3, 0.4],
        },
        limit=5,
        prefetch_limit=15,
    )

    assert len(results) == 1
    assert results[0].text == "Ответ из документа"
    call_kwargs = mock_qdrant_client.query_points.call_args.kwargs
    assert isinstance(call_kwargs["query"], models.FusionQuery)
    assert call_kwargs["query"].fusion == models.Fusion.RRF
    assert len(call_kwargs["prefetch"]) == 2
    assert {p.using for p in call_kwargs["prefetch"]} == {"text", "image"}


async def test_search_raises_when_no_vectors_provided(
    qdrant_store: QdrantStore,
) -> None:
    chat_id = uuid4()

    with pytest.raises(ValueError, match="At least one"):
        await qdrant_store.search(chat_id=chat_id, vectors={})
