import asyncio
from io import BytesIO

import msgspec
import structlog
from PIL import Image
from temporalio import activity

from src.choices import VectorModality
from src.clients.qdrant import QdrantStore
from src.clients.s3 import S3Storage
from src.schemas.ingestion import (
    EmbedAndIndexInput,
    EmbedAndIndexOutput,
    ExtractDocumentInput,
    ExtractDocumentOutput,
    IngestionManifest,
    ManifestImageChunk,
    ManifestTextChunk,
)
from src.schemas.qdrant import ChunkToUpsert
from src.services.rag.chunker import chunk_text
from src.services.rag.embeddings import FastEmbedder
from src.services.rag.parser import DocumentParser
from src.settings.ingestion import IngestionSettings, ingestion_settings

logger = structlog.get_logger(__name__)


class IngestionActivities:
    def __init__(
        self,
        s3: S3Storage,
        qdrant: QdrantStore,
        embedder: FastEmbedder,
        parser: DocumentParser | None = None,
        settings: IngestionSettings = ingestion_settings,
    ) -> None:
        self._s3 = s3
        self._qdrant = qdrant
        self._embedder = embedder
        self._parser = parser or DocumentParser()
        self._settings = settings

    @activity.defn(name="extract_document")
    async def extract_document(
        self, params: ExtractDocumentInput
    ) -> ExtractDocumentOutput:
        raw_bytes = await self._s3.download(params.file_s3_key)
        parsed = await asyncio.to_thread(self._parser.parse, raw_bytes, params.filename)

        text_chunks: list[ManifestTextChunk] = []
        text_idx = 0
        for page in parsed.pages:
            for piece in chunk_text(
                page.text,
                chunk_size=self._settings.chunk_size,
                chunk_overlap=self._settings.chunk_overlap,
            ):
                text_chunks.append(
                    ManifestTextChunk(
                        chunk_index=text_idx,
                        text=piece,
                        page_number=page.page_number,
                    )
                )
                text_idx += 1

        base_prefix = f"chats/{params.chat_id}/documents/{params.document_id}"
        image_chunks: list[ManifestImageChunk] = []
        for img_idx, image in enumerate(parsed.images):
            image_key = f"{base_prefix}/images/{img_idx}.png"
            await self._s3.upload(image_key, image.data)
            image_chunks.append(
                ManifestImageChunk(
                    chunk_index=img_idx,
                    image_s3_key=image_key,
                    page_number=image.page_number,
                )
            )

        manifest = IngestionManifest(
            chat_id=params.chat_id,
            document_id=params.document_id,
            text_chunks=text_chunks,
            image_chunks=image_chunks,
        )
        manifest_key = f"{base_prefix}/manifest.json"
        await self._s3.upload(manifest_key, msgspec.json.encode(manifest))

        logger.info(
            "document_extracted",
            document_id=str(params.document_id),
            text_chunks=len(text_chunks),
            image_chunks=len(image_chunks),
            manifest_key=manifest_key,
        )
        return ExtractDocumentOutput(
            manifest_s3_key=manifest_key,
            text_chunks_count=len(text_chunks),
            image_chunks_count=len(image_chunks),
        )

    @activity.defn(name="embed_and_index_document")
    async def embed_and_index_document(
        self, params: EmbedAndIndexInput
    ) -> EmbedAndIndexOutput:
        raw_manifest = await self._s3.download(params.manifest_s3_key)
        manifest = msgspec.json.decode(raw_manifest, type=IngestionManifest)

        start_stage, start_index = _read_heartbeat_progress()

        if start_stage == "text":
            for offset in range(
                start_index,
                len(manifest.text_chunks),
                self._settings.text_batch_size,
            ):
                text_batch = manifest.text_chunks[
                    offset : offset + self._settings.text_batch_size
                ]
                vectors = await asyncio.to_thread(
                    self._embedder.embed_texts, [c.text for c in text_batch]
                )
                chunks_to_upsert = [
                    ChunkToUpsert(
                        chunk_index=chunk.chunk_index,
                        modality=VectorModality.TEXT,
                        text=chunk.text,
                        page_number=chunk.page_number,
                        text_vector=vector,
                    )
                    for chunk, vector in zip(text_batch, vectors, strict=True)
                ]
                await self._qdrant.upsert_chunks(
                    chat_id=manifest.chat_id,
                    document_id=manifest.document_id,
                    chunks=chunks_to_upsert,
                )
                activity.heartbeat(
                    {"stage": "text", "next_index": offset + len(text_batch)}
                )
            image_start_index = 0
        else:
            image_start_index = start_index

        for offset in range(
            image_start_index,
            len(manifest.image_chunks),
            self._settings.image_batch_size,
        ):
            image_batch = manifest.image_chunks[
                offset : offset + self._settings.image_batch_size
            ]
            pil_images: list[Image.Image] = []
            for img_chunk in image_batch:
                img_bytes = await self._s3.download(img_chunk.image_s3_key)
                pil_images.append(_bytes_to_rgb_image(img_bytes))

            vectors = await asyncio.to_thread(self._embedder.embed_images, pil_images)
            chunks_to_upsert = [
                ChunkToUpsert(
                    chunk_index=chunk.chunk_index,
                    modality=VectorModality.IMAGE,
                    image_s3_key=chunk.image_s3_key,
                    page_number=chunk.page_number,
                    image_vector=vector,
                )
                for chunk, vector in zip(image_batch, vectors, strict=True)
            ]
            await self._qdrant.upsert_chunks(
                chat_id=manifest.chat_id,
                document_id=manifest.document_id,
                chunks=chunks_to_upsert,
            )
            activity.heartbeat(
                {"stage": "image", "next_index": offset + len(image_batch)}
            )

        logger.info(
            "document_indexed",
            document_id=str(manifest.document_id),
            text_chunks=len(manifest.text_chunks),
            image_chunks=len(manifest.image_chunks),
        )
        return EmbedAndIndexOutput(
            indexed_text_chunks=len(manifest.text_chunks),
            indexed_image_chunks=len(manifest.image_chunks),
        )


def _bytes_to_rgb_image(data: bytes) -> Image.Image:
    with Image.open(BytesIO(data)) as img:
        return img.convert("RGB")


def _read_heartbeat_progress() -> tuple[str, int]:
    details = activity.info().heartbeat_details
    if not details:
        return ("text", 0)

    last = details[0]
    if isinstance(last, dict):
        stage = str(last.get("stage", "text"))
        next_index = int(last.get("next_index", 0))
        return (stage, next_index)
    return ("text", 0)
