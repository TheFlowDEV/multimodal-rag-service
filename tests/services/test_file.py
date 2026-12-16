import datetime
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from src.choices import FilePreprocessingStatus
from src.exceptions import FileTooLargeError, InvalidFileError, NotFoundError
from src.orm.models import Chat, Document
from src.schemas.deletion import DeleteDocumentWorkflowInput
from src.schemas.ingestion import IngestionWorkflowInput
from src.services.file import FileService
from src.settings.ingestion import IngestionSettings
from src.settings.temporal import TemporalSettings


@pytest.fixture
def mock_uow() -> MagicMock:
    session = AsyncMock()
    uow = MagicMock()
    uow.__aenter__ = AsyncMock(return_value=session)
    uow.__aexit__ = AsyncMock(return_value=None)
    return uow


@pytest.fixture
def mock_s3() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def mock_temporal() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def file_service(
    mock_uow: MagicMock,
    mock_s3: AsyncMock,
    mock_temporal: AsyncMock,
) -> FileService:
    return FileService(
        uow=mock_uow,
        s3=mock_s3,
        temporal=mock_temporal,
        ingestion_cfg=IngestionSettings(max_file_size_bytes=1024),
        temporal_cfg=TemporalSettings(
            task_queue="light-q",
            heavy_task_queue="heavy-q",
        ),
    )


def _make_document(chat_id, document_id=None) -> Document:
    doc = Document(
        chat_id=chat_id,
        filename="report.pdf",
        file_s3_key=f"chats/{chat_id}/documents/{document_id}/source/report.pdf",
        file_size_bytes=12,
        status=FilePreprocessingStatus.PENDING,
    )
    doc.id = document_id or uuid4()
    doc.created_at = datetime.datetime.now(datetime.UTC)
    return doc


async def test_upload_file_saves_to_s3_db_and_starts_workflow(
    file_service: FileService,
    mock_s3: AsyncMock,
    mock_temporal: AsyncMock,
) -> None:
    user_id = uuid4()
    chat_id = uuid4()
    chat = Chat(user_id=user_id)
    chat.id = chat_id

    async def _create_doc(**kwargs):
        return _make_document(
            chat_id=kwargs["chat_id"], document_id=kwargs["document_id"]
        )

    with (
        patch("src.services.file.ChatRepository") as chat_repo,
        patch("src.services.file.DocumentRepository") as doc_repo,
    ):
        chat_repo.return_value.get_user_chat = AsyncMock(return_value=chat)
        doc_repo.return_value.create = AsyncMock(side_effect=_create_doc)

        result = await file_service.upload_file(
            user_id=user_id,
            chat_id=chat_id,
            filename="../../report.pdf",
            data=b"%PDF-1.4...",
            content_type="application/pdf",
        )

    assert result.chat_id == chat_id
    assert result.filename == "report.pdf"
    assert result.status == FilePreprocessingStatus.PENDING

    mock_s3.upload.assert_awaited_once()
    s3_args = mock_s3.upload.await_args
    assert s3_args.args[0] == f"chats/{chat_id}/documents/{result.id}/source/report.pdf"
    assert s3_args.kwargs["content_type"] == "application/pdf"

    mock_temporal.start_workflow.assert_awaited_once()
    wf_call = mock_temporal.start_workflow.await_args
    wf_input = wf_call.args[1]
    assert isinstance(wf_input, IngestionWorkflowInput)
    assert wf_input.document_id == result.id
    assert wf_input.heavy_task_queue == "heavy-q"
    assert wf_call.kwargs["id"] == f"ingest-document-{result.id}"
    assert wf_call.kwargs["task_queue"] == "light-q"


@pytest.mark.parametrize(
    ("filename", "data", "exc_cls"),
    [
        ("", b"abc", InvalidFileError),
        ("archive.zip", b"abc", InvalidFileError),
        ("notes.txt", b"", InvalidFileError),
        ("big.pdf", b"x" * 2048, FileTooLargeError),
    ],
)
async def test_upload_file_validation_errors(
    file_service: FileService,
    mock_s3: AsyncMock,
    filename: str,
    data: bytes,
    exc_cls: type[Exception],
) -> None:
    user_id = uuid4()
    chat_id = uuid4()

    with pytest.raises(exc_cls):
        await file_service.upload_file(
            user_id=user_id,
            chat_id=chat_id,
            filename=filename,
            data=data,
        )

    mock_s3.upload.assert_not_awaited()


async def test_upload_file_raises_when_chat_not_found(
    file_service: FileService,
    mock_s3: AsyncMock,
) -> None:
    with patch("src.services.file.ChatRepository") as chat_repo:
        chat_repo.return_value.get_user_chat = AsyncMock(return_value=None)

        with pytest.raises(NotFoundError):
            await file_service.upload_file(
                user_id=uuid4(),
                chat_id=uuid4(),
                filename="notes.md",
                data=b"# hello",
            )

    mock_s3.upload.assert_not_awaited()


async def test_upload_file_cleans_up_s3_if_db_fails(
    file_service: FileService,
    mock_s3: AsyncMock,
    mock_temporal: AsyncMock,
) -> None:
    user_id = uuid4()
    chat_id = uuid4()

    with (
        patch("src.services.file.ChatRepository") as chat_repo,
        patch("src.services.file.DocumentRepository") as doc_repo,
    ):
        chat_repo.return_value.get_user_chat = AsyncMock(
            return_value=Chat(user_id=user_id)
        )
        doc_repo.return_value.create = AsyncMock(side_effect=RuntimeError("DB down"))

        with pytest.raises(RuntimeError, match="DB down"):
            await file_service.upload_file(
                user_id=user_id,
                chat_id=chat_id,
                filename="notes.txt",
                data=b"hello",
            )

    mock_s3.upload.assert_awaited_once()
    mock_s3.delete.assert_awaited_once()
    mock_temporal.start_workflow.assert_not_awaited()


async def test_upload_file_marks_failed_if_temporal_start_fails(
    file_service: FileService,
    mock_temporal: AsyncMock,
) -> None:
    user_id = uuid4()
    chat_id = uuid4()
    mock_temporal.start_workflow.side_effect = RuntimeError("Temporal unavailable")

    async def _create_doc(**kwargs):
        return _make_document(
            chat_id=kwargs["chat_id"], document_id=kwargs["document_id"]
        )

    with (
        patch("src.services.file.ChatRepository") as chat_repo,
        patch("src.services.file.DocumentRepository") as doc_repo,
    ):
        chat_repo.return_value.get_user_chat = AsyncMock(
            return_value=Chat(user_id=user_id)
        )
        doc_repo.return_value.create = AsyncMock(side_effect=_create_doc)
        doc_repo.return_value.update_status = AsyncMock()

        with pytest.raises(RuntimeError, match="Temporal unavailable"):
            await file_service.upload_file(
                user_id=user_id,
                chat_id=chat_id,
                filename="notes.txt",
                data=b"hello",
            )

        doc_repo.return_value.update_status.assert_awaited_once()
        update_kwargs = doc_repo.return_value.update_status.await_args.kwargs
        assert update_kwargs["status"] == FilePreprocessingStatus.FAILED
        assert "Temporal unavailable" in update_kwargs["error_message"]


async def test_delete_file_marks_deleting_and_starts_workflow(
    file_service: FileService,
    mock_temporal: AsyncMock,
) -> None:
    user_id = uuid4()
    chat_id = uuid4()
    doc = _make_document(chat_id=chat_id)
    doc.status = FilePreprocessingStatus.COMPLETED

    with patch("src.services.file.DocumentRepository") as doc_repo:
        doc_repo.return_value.get_user_document = AsyncMock(return_value=doc)
        doc_repo.return_value.update_status = AsyncMock()

        await file_service.delete_file(user_id=user_id, document_id=doc.id)

        doc_repo.return_value.get_user_document.assert_awaited_once_with(
            document_id=doc.id, user_id=user_id
        )
        doc_repo.return_value.update_status.assert_awaited_once_with(
            document_id=doc.id,
            status=FilePreprocessingStatus.DELETING,
            error_message=None,
        )

    mock_temporal.start_workflow.assert_awaited_once()
    wf_call = mock_temporal.start_workflow.await_args
    assert wf_call.args[1] == DeleteDocumentWorkflowInput(
        chat_id=chat_id,
        document_id=doc.id,
        ingestion_workflow_id=f"ingest-document-{doc.id}",
    )
    assert wf_call.kwargs["id"] == f"delete-document-{doc.id}"
    assert wf_call.kwargs["task_queue"] == "light-q"


async def test_delete_file_reverts_status_if_temporal_fails(
    file_service: FileService,
    mock_temporal: AsyncMock,
) -> None:
    user_id = uuid4()
    chat_id = uuid4()
    doc = _make_document(chat_id=chat_id)
    doc.status = FilePreprocessingStatus.COMPLETED
    mock_temporal.start_workflow.side_effect = RuntimeError("Temporal down")

    with patch("src.services.file.DocumentRepository") as doc_repo:
        doc_repo.return_value.get_user_document = AsyncMock(return_value=doc)
        doc_repo.return_value.update_status = AsyncMock()

        with pytest.raises(RuntimeError, match="Temporal down"):
            await file_service.delete_file(user_id=user_id, document_id=doc.id)

        assert doc_repo.return_value.update_status.await_count == 2
        revert_kwargs = doc_repo.return_value.update_status.await_args_list[1].kwargs
        assert revert_kwargs["status"] == FilePreprocessingStatus.COMPLETED
