from uuid import uuid4

import httpx
import msgspec

from src.choices import VectorModality
from src.clients.ml import MLClient
from src.schemas.ml import EmbeddingsResponse, RerankResponse
from src.schemas.qdrant import RetrievedChunk


async def test_embed_texts_posts_payload_and_decodes_vectors() -> None:
    captured: list[tuple[str, bytes]] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        captured.append((request.url.path, request.content))
        return httpx.Response(
            200, content=msgspec.json.encode(EmbeddingsResponse(vectors=[[0.1, 0.2]]))
        )

    async with httpx.AsyncClient(
        base_url="http://ml-service", transport=httpx.MockTransport(_handler)
    ) as http_client:
        ml = MLClient(client=http_client)

        vectors = await ml.embed_texts(["привет"])

    assert vectors == [[0.1, 0.2]]
    assert captured[0][0] == "/embed/texts"
    assert msgspec.json.decode(captured[0][1]) == {"texts": ["привет"]}


async def test_embed_image_queries_posts_to_image_queries_endpoint() -> None:
    captured_paths: list[str] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        captured_paths.append(request.url.path)
        return httpx.Response(
            200, content=msgspec.json.encode(EmbeddingsResponse(vectors=[[0.3, 0.4]]))
        )

    async with httpx.AsyncClient(
        base_url="http://ml-service", transport=httpx.MockTransport(_handler)
    ) as http_client:
        ml = MLClient(client=http_client)

        vectors = await ml.embed_image_queries(["график"])

    assert vectors == [[0.3, 0.4]]
    assert captured_paths == ["/embed/image-queries"]


async def test_embed_images_sends_s3_keys() -> None:
    captured: list[tuple[str, bytes]] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        captured.append((request.url.path, request.content))
        return httpx.Response(
            200, content=msgspec.json.encode(EmbeddingsResponse(vectors=[[0.5, 0.6]]))
        )

    async with httpx.AsyncClient(
        base_url="http://ml-service", transport=httpx.MockTransport(_handler)
    ) as http_client:
        ml = MLClient(client=http_client)

        vectors = await ml.embed_images(["chats/1/docs/1/images/0.png"])

    assert vectors == [[0.5, 0.6]]
    assert captured[0][0] == "/embed/images"
    assert msgspec.json.decode(captured[0][1]) == {
        "s3_keys": ["chats/1/docs/1/images/0.png"]
    }


async def test_embed_empty_inputs_skip_http_calls() -> None:
    called = False

    def _handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(500)

    async with httpx.AsyncClient(
        base_url="http://ml-service", transport=httpx.MockTransport(_handler)
    ) as http_client:
        ml = MLClient(client=http_client)

        t_res = await ml.embed_texts([])
        iq_res = await ml.embed_image_queries([])
        i_res = await ml.embed_images([])

    assert t_res == []
    assert iq_res == []
    assert i_res == []
    assert not called


async def test_rerank_sorts_text_chunks_and_preserves_image_chunks() -> None:
    doc_id = uuid4()
    chunks = [
        RetrievedChunk(
            document_id=doc_id,
            chunk_index=0,
            score=0.8,
            modality=VectorModality.TEXT,
            text="слабый",
        ),
        RetrievedChunk(
            document_id=doc_id,
            chunk_index=1,
            score=0.5,
            modality=VectorModality.TEXT,
            text="сильный",
        ),
        RetrievedChunk(
            document_id=doc_id,
            chunk_index=0,
            score=0.3,
            modality=VectorModality.IMAGE,
            image_s3_key="img.png",
        ),
    ]

    def _handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, content=msgspec.json.encode(RerankResponse(scores=[0.2, 0.95]))
        )

    async with httpx.AsyncClient(
        base_url="http://ml-service", transport=httpx.MockTransport(_handler)
    ) as http_client:
        ml = MLClient(client=http_client)

        reranked = await ml.rerank("вопрос", chunks, top_k=2, max_image_only=1)

    assert len(reranked) == 2
    assert reranked[0].chunk_index == 1
    assert reranked[0].score == 0.95
    assert reranked[1].modality == VectorModality.IMAGE
