import dataclasses
from io import BytesIO
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import msgspec
import pytest
from PIL import Image
from temporalio.testing import ActivityEnvironment

from src.choices import FilePreprocessingStatus, VectorModality
from src.schemas.ingestion import (
    EmbedAndIndexInput,
    EmbedAndIndexOutput,
    ExtractDocumentInput,
    ExtractDocumentOutput,
    IngestionManifest,
    IngestionWorkflowInput,
    ManifestImageChunk,
    ManifestTextChunk,
    UpdateDocumentStatusInput,
)
from src.services.rag.parser import DocumentParser
from src.settings.ingestion import IngestionSettings
from src.workflows.activities.ingestion import IngestionActivities
from src.workflows.converter import msgspec_data_converter
from src.workflows.ingestion import DocumentIngestionWorkflow


def _make_png(width: int = 128, height: int = 128) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (width, height), color=(40, 80, 120)).save(buf, format="PNG")
    return buf.getvalue()


def test_msgspec_data_converter_roundtrip() -> None:
    original = UpdateDocumentStatusInput(
        document_id=uuid4(),
        status=FilePreprocessingStatus.PROCESSING,
        error_message=None,
    )
    converter = msgspec_data_converter.payload_converter
    payload = converter.to_payload(original)
    decoded = converter.from_payload(payload, UpdateDocumentStatusInput)

    assert decoded == original


async def test_extract_document_uploads_images_and_manifest() -> None:
    chat_id = uuid4()
    document_id = uuid4()
    storage: dict[str, bytes] = {
        "raw/notes.md": "# Раздел 1\n\nОчень полезный текст для поиска.".encode()
    }

    s3 = AsyncMock()
    s3.download.side_effect = lambda key: storage[key]

    async def _upload(key: str, data: bytes) -> None:
        storage[key] = data

    s3.upload.side_effect = _upload

    activities = IngestionActivities(
        s3=s3,
        qdrant=AsyncMock(),
        embedder=MagicMock(),
        parser=DocumentParser(),
    )

    env = ActivityEnvironment()
    result = await env.run(
        activities.extract_document,
        ExtractDocumentInput(
            chat_id=chat_id,
            document_id=document_id,
            file_s3_key="raw/notes.md",
            filename="notes.md",
        ),
    )

    assert result.text_chunks_count == 1
    assert result.image_chunks_count == 0
    assert result.manifest_s3_key in storage

    manifest = msgspec.json.decode(
        storage[result.manifest_s3_key], type=IngestionManifest
    )
    assert manifest.chat_id == chat_id
    assert manifest.document_id == document_id
    assert len(manifest.text_chunks) == 1
    assert "полезный текст" in manifest.text_chunks[0].text


async def test_embed_and_index_batches_and_resumes_from_heartbeat() -> None:
    chat_id = uuid4()
    document_id = uuid4()
    img_key = f"chats/{chat_id}/documents/{document_id}/images/0.png"
    manifest_key = f"chats/{chat_id}/documents/{document_id}/manifest.json"

    manifest = IngestionManifest(
        chat_id=chat_id,
        document_id=document_id,
        text_chunks=[
            ManifestTextChunk(chunk_index=0, text="chunk 0", page_number=1),
            ManifestTextChunk(chunk_index=1, text="chunk 1", page_number=1),
            ManifestTextChunk(chunk_index=2, text="chunk 2", page_number=2),
        ],
        image_chunks=[
            ManifestImageChunk(chunk_index=0, image_s3_key=img_key, page_number=2)
        ],
    )
    storage: dict[str, bytes] = {
        manifest_key: msgspec.json.encode(manifest),
        img_key: _make_png(),
    }

    s3 = AsyncMock()
    s3.download.side_effect = lambda key: storage[key]
    qdrant = AsyncMock()
    embedder = MagicMock()
    embedder.embed_texts.side_effect = lambda texts: [[0.1, 0.2] for _ in texts]
    embedder.embed_images.side_effect = lambda imgs: [[0.5, 0.6] for _ in imgs]

    activities = IngestionActivities(
        s3=s3,
        qdrant=qdrant,
        embedder=embedder,
        settings=IngestionSettings(text_batch_size=2, image_batch_size=2),
    )

    env = ActivityEnvironment()
    env.info = dataclasses.replace(
        env.info,
        heartbeat_details=[{"stage": "text", "next_index": 2}],
    )
    heartbeats: list[tuple[Any, ...]] = []
    env.on_heartbeat = lambda *args: heartbeats.append(args)

    result = await env.run(
        activities.embed_and_index_document,
        EmbedAndIndexInput(manifest_s3_key=manifest_key),
    )

    assert result == EmbedAndIndexOutput(indexed_text_chunks=3, indexed_image_chunks=1)
    assert qdrant.upsert_chunks.await_count == 2

    first_call_chunks = qdrant.upsert_chunks.await_args_list[0].kwargs["chunks"]
    assert [c.chunk_index for c in first_call_chunks] == [2]
    assert first_call_chunks[0].modality == VectorModality.TEXT

    second_call_chunks = qdrant.upsert_chunks.await_args_list[1].kwargs["chunks"]
    assert [c.chunk_index for c in second_call_chunks] == [0]
    assert second_call_chunks[0].modality == VectorModality.IMAGE
    assert second_call_chunks[0].image_s3_key == img_key

    assert heartbeats == [
        ({"stage": "text", "next_index": 3},),
        ({"stage": "image", "next_index": 1},),
    ]


async def test_workflow_success_updates_statuses_and_runs_heavy_steps() -> None:
    wf = DocumentIngestionWorkflow()
    params = IngestionWorkflowInput(
        chat_id=uuid4(),
        document_id=uuid4(),
        file_s3_key="chats/1/raw/doc.pdf",
        filename="doc.pdf",
        heavy_task_queue="heavy-queue",
    )

    calls: list[tuple[str, object, str | None]] = []

    async def _fake_execute(method, arg, **kwargs):
        calls.append((method.__name__, arg, kwargs.get("task_queue")))
        if method.__name__ == "extract_document":
            return ExtractDocumentOutput(
                manifest_s3_key="chats/1/manifest.json",
                text_chunks_count=4,
                image_chunks_count=1,
            )
        if method.__name__ == "embed_and_index_document":
            return EmbedAndIndexOutput(indexed_text_chunks=4, indexed_image_chunks=1)
        return None

    with patch(
        "src.workflows.ingestion.workflow.execute_activity_method",
        side_effect=_fake_execute,
    ):
        output = await wf.run(params)

    assert output == EmbedAndIndexOutput(indexed_text_chunks=4, indexed_image_chunks=1)
    assert [name for name, _, _ in calls] == [
        "update_document_status",
        "extract_document",
        "embed_and_index_document",
        "update_document_status",
    ]
    assert calls[0][1].status == FilePreprocessingStatus.PROCESSING  # type: ignore[attr-defined]
    assert calls[1][2] == "heavy-queue"
    assert calls[2][2] == "heavy-queue"
    assert calls[3][1].status == FilePreprocessingStatus.COMPLETED  # type: ignore[attr-defined]


async def test_workflow_marks_document_failed_on_error() -> None:
    wf = DocumentIngestionWorkflow()
    params = IngestionWorkflowInput(
        chat_id=uuid4(),
        document_id=uuid4(),
        file_s3_key="chats/1/raw/broken.pdf",
        filename="broken.pdf",
        heavy_task_queue="heavy-queue",
    )

    status_updates: list[tuple[FilePreprocessingStatus, str | None]] = []

    async def _fake_execute(method, arg, **kwargs):
        if method.__name__ == "update_document_status":
            status_updates.append((arg.status, arg.error_message))
            return
        raise RuntimeError("PDF corrupted")

    with (
        patch(
            "src.workflows.ingestion.workflow.execute_activity_method",
            side_effect=_fake_execute,
        ),
        pytest.raises(RuntimeError, match="PDF corrupted"),
    ):
        await wf.run(params)

    assert status_updates == [
        (FilePreprocessingStatus.PROCESSING, None),
        (FilePreprocessingStatus.FAILED, "PDF corrupted"),
    ]
