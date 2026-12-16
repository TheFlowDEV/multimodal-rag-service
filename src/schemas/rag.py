from uuid import UUID

import msgspec

from src.choices import VectorModality


class ChunkInfo(msgspec.Struct, frozen=True, kw_only=True):
    chunk_index: int
    modality: VectorModality
    text: str | None = None
    image_s3_key: str | None = None
    page_number: int | None = None


class ChunkToUpsert(ChunkInfo, frozen=True, kw_only=True):
    text_vector: list[float] | None = None
    image_vector: list[float] | None = None


class RetrievedChunk(ChunkInfo, frozen=True, kw_only=True):
    document_id: UUID
    score: float
