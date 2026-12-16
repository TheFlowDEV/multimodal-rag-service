from uuid import uuid4

import httpx
import msgspec

from src.choices import VectorModality
from src.clients.ml import MLClient
from src.schemas.ml import EmbeddingsResponse, RerankResponse
from src.schemas.qdrant import RetrievedChunk


async def test_ml_client_embed_and_rerank() -> None:
    seen_paths: list[str] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        seen_paths.append(request.url.path)
        if request.url.path in {
            "/embed/texts",
            "/embed/image-queries",
            "/embed/images",
        }:
            return httpx.Response(
                200,
                content=msgspec.json.encode(EmbeddingsResponse(vectors=[[0.1, 0.2]])),
            )
        if request.url.path == "/rerank":
            return httpx.Response(
                200,
                content=msgspec.json.encode(RerankResponse(scores=[0.2, 0.95])),
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(
        base_url="http://ml-service",
        transport=httpx.MockTransport(_handler),
    ) as http_client:
        ml = MLClient(client=http_client)

        assert await ml.embed_texts(["привет"]) == [[0.1, 0.2]]
        assert await ml.embed_image_queries(["график"]) == [[0.1, 0.2]]
        assert await ml.embed_images(["chats/1/docs/1/images/0.png"]) == [[0.1, 0.2]]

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
        reranked = await ml.rerank("вопрос", chunks, top_k=2, max_image_only=1)

    assert seen_paths == [
        "/embed/texts",
        "/embed/image-queries",
        "/embed/images",
        "/rerank",
    ]
    assert len(reranked) == 2
    assert reranked[0].chunk_index == 1
    assert reranked[0].score == 0.95
    assert reranked[1].modality == VectorModality.IMAGE
