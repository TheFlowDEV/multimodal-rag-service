from collections.abc import Sequence
from functools import cached_property

import msgspec
from fastembed.rerank.cross_encoder import TextCrossEncoder

from src.schemas.qdrant import RetrievedChunk
from src.settings.reranker import RerankerSettings, reranker_settings


class CrossEncoderReranker:
    def __init__(self, settings: RerankerSettings = reranker_settings) -> None:
        self._settings = settings

    @cached_property
    def model(self) -> TextCrossEncoder:
        return TextCrossEncoder(self._settings.model)

    def rerank(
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

        scores = list(
            self.model.rerank(
                query=query,
                documents=[chunk.text or "" for chunk in text_chunks],
                batch_size=self._settings.batch_size,
            )
        )
        rescored_text = [
            msgspec.structs.replace(chunk, score=float(score))
            for chunk, score in zip(text_chunks, scores, strict=True)
        ]
        rescored_text.sort(key=lambda item: item.score, reverse=True)

        return [*rescored_text[:text_budget], *kept_images]
