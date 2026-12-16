from collections.abc import Sequence

import httpx
import msgspec

from src.schemas.ml import (
    EmbeddingsResponse,
    EmbedImagesRequest,
    EmbedTextsRequest,
    RerankRequest,
    RerankResponse,
)
from src.schemas.qdrant import RetrievedChunk


class MLClient:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    async def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        payload = msgspec.json.encode(EmbedTextsRequest(texts=list(texts)))
        response = await self._client.post(
            "/embed/texts",
            content=payload,
            headers={"Content-Type": "application/json"},
        )
        response.raise_for_status()
        return msgspec.json.decode(response.content, type=EmbeddingsResponse).vectors

    async def embed_image_queries(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        payload = msgspec.json.encode(EmbedTextsRequest(texts=list(texts)))
        response = await self._client.post(
            "/embed/image-queries",
            content=payload,
            headers={"Content-Type": "application/json"},
        )
        response.raise_for_status()
        return msgspec.json.decode(response.content, type=EmbeddingsResponse).vectors

    async def embed_images(self, s3_keys: Sequence[str]) -> list[list[float]]:
        if not s3_keys:
            return []
        payload = msgspec.json.encode(EmbedImagesRequest(s3_keys=list(s3_keys)))
        response = await self._client.post(
            "/embed/images",
            content=payload,
            headers={"Content-Type": "application/json"},
        )
        response.raise_for_status()
        return msgspec.json.decode(response.content, type=EmbeddingsResponse).vectors

    async def rerank(
        self,
        query: str,
        chunks: Sequence[RetrievedChunk],
        *,
        top_k: int,
        max_image_only: int = 2,
    ) -> list[RetrievedChunk]:
        if not chunks or top_k <= 0:
            return []

        text_chunks: list[RetrievedChunk] = []
        image_only_chunks: list[RetrievedChunk] = []
        for chunk in chunks:
            if chunk.text:
                text_chunks.append(chunk)
            else:
                image_only_chunks.append(chunk)

        kept_images = image_only_chunks[: min(max_image_only, top_k)]
        text_budget = top_k - len(kept_images)

        if not text_chunks or text_budget <= 0:
            return kept_images[:top_k]

        payload = msgspec.json.encode(
            RerankRequest(
                query=query,
                documents=[chunk.text or "" for chunk in text_chunks],
            )
        )
        response = await self._client.post(
            "/rerank",
            content=payload,
            headers={"Content-Type": "application/json"},
        )
        response.raise_for_status()
        scores = msgspec.json.decode(response.content, type=RerankResponse).scores

        rescored_text = [
            msgspec.structs.replace(chunk, score=score)
            for chunk, score in zip(text_chunks, scores, strict=True)
        ]
        rescored_text.sort(key=lambda item: item.score, reverse=True)
        return [*rescored_text[:text_budget], *kept_images]
