from uuid import UUID

import msgspec

from src.choices import FilePreprocessingStatus


class ManifestTextChunk(msgspec.Struct, frozen=True, kw_only=True):
    chunk_index: int
    text: str
    page_number: int | None = None


class ManifestImageChunk(msgspec.Struct, frozen=True, kw_only=True):
    chunk_index: int
    image_s3_key: str
    page_number: int | None = None


class IngestionManifest(msgspec.Struct, frozen=True, kw_only=True):
    chat_id: UUID
    document_id: UUID
    text_chunks: list[ManifestTextChunk]
    image_chunks: list[ManifestImageChunk]


class IngestionWorkflowInput(msgspec.Struct, frozen=True, kw_only=True):
    chat_id: UUID
    document_id: UUID
    file_s3_key: str
    filename: str
    heavy_task_queue: str


class UpdateDocumentStatusInput(msgspec.Struct, frozen=True, kw_only=True):
    document_id: UUID
    status: FilePreprocessingStatus
    error_message: str | None = None


class ExtractDocumentInput(msgspec.Struct, frozen=True, kw_only=True):
    chat_id: UUID
    document_id: UUID
    file_s3_key: str
    filename: str


class ExtractDocumentOutput(msgspec.Struct, frozen=True, kw_only=True):
    manifest_s3_key: str
    text_chunks_count: int
    image_chunks_count: int


class EmbedAndIndexInput(msgspec.Struct, frozen=True, kw_only=True):
    manifest_s3_key: str


class EmbedAndIndexOutput(msgspec.Struct, frozen=True, kw_only=True):
    indexed_text_chunks: int
    indexed_image_chunks: int
