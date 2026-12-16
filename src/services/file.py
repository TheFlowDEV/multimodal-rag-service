from contextlib import suppress
from pathlib import Path
from uuid import UUID, uuid4

import structlog
from temporalio.client import Client

from src.choices import FilePreprocessingStatus
from src.clients.s3 import S3Storage
from src.exceptions import FileTooLargeError, InvalidFileError, NotFoundError
from src.orm.models import Document
from src.orm.unit_of_work import AsyncUnitOfWork
from src.repositories.chat import ChatRepository
from src.repositories.document import DocumentRepository
from src.schemas.deletion import DeleteDocumentWorkflowInput
from src.schemas.file import DocumentResponse
from src.schemas.ingestion import IngestionWorkflowInput
from src.services.rag.parser import (
    SUPPORTED_IMAGE_EXTENSIONS,
    SUPPORTED_TEXT_EXTENSIONS,
)
from src.settings.ingestion import IngestionSettings, ingestion_settings
from src.settings.temporal import TemporalSettings, temporal_settings
from src.workflows.deletion import DeleteDocumentWorkflow
from src.workflows.ingestion import DocumentIngestionWorkflow

logger = structlog.get_logger(__name__)

SUPPORTED_EXTENSIONS = frozenset(
    {".pdf", *SUPPORTED_IMAGE_EXTENSIONS, *SUPPORTED_TEXT_EXTENSIONS}
)


class FileService:
    def __init__(
        self,
        uow: AsyncUnitOfWork,
        s3: S3Storage,
        temporal: Client,
        ingestion_cfg: IngestionSettings = ingestion_settings,
        temporal_cfg: TemporalSettings = temporal_settings,
    ) -> None:
        self._uow = uow
        self._s3 = s3
        self._temporal = temporal
        self._ingestion_cfg = ingestion_cfg
        self._temporal_cfg = temporal_cfg

    async def upload_file(
        self,
        *,
        user_id: UUID,
        chat_id: UUID,
        filename: str,
        data: bytes,
        content_type: str | None = None,
    ) -> DocumentResponse:
        safe_name = self._validate_file(filename, data)
        await self._ensure_user_chat(chat_id=chat_id, user_id=user_id)

        document_id = uuid4()
        s3_key = f"chats/{chat_id}/documents/{document_id}/source/{safe_name}"

        await self._s3.upload(s3_key, data, content_type=content_type)

        try:
            async with self._uow as session:
                doc_repo = DocumentRepository(session)
                document = await doc_repo.create(
                    document_id=document_id,
                    chat_id=chat_id,
                    filename=safe_name,
                    file_s3_key=s3_key,
                    file_size_bytes=len(data),
                    status=FilePreprocessingStatus.PENDING,
                )
        except Exception:
            with suppress(Exception):
                await self._s3.delete(s3_key)
            raise

        try:
            await self._temporal.start_workflow(
                DocumentIngestionWorkflow.run,
                IngestionWorkflowInput(
                    chat_id=chat_id,
                    document_id=document_id,
                    file_s3_key=s3_key,
                    filename=safe_name,
                    heavy_task_queue=self._temporal_cfg.heavy_task_queue,
                ),
                id=self._ingestion_workflow_id(document_id),
                task_queue=self._temporal_cfg.task_queue,
            )
        except Exception as exc:
            logger.error(
                "ingestion_workflow_start_failed",
                document_id=str(document_id),
                error=str(exc),
            )
            async with self._uow as session:
                doc_repo = DocumentRepository(session)
                await doc_repo.update_status(
                    document_id=document_id,
                    status=FilePreprocessingStatus.FAILED,
                    error_message=f"Failed to start ingestion workflow: {exc}",
                )
            raise

        logger.info(
            "document_uploaded",
            document_id=str(document_id),
            chat_id=str(chat_id),
            filename=safe_name,
            size_bytes=len(data),
        )
        return self._to_response(document)

    async def list_files(
        self, *, user_id: UUID, chat_id: UUID
    ) -> list[DocumentResponse]:
        async with self._uow as session:
            chat = await ChatRepository(session).get_user_chat(
                chat_id=chat_id, user_id=user_id
            )
            if chat is None:
                raise NotFoundError("Чат не найден")
            documents = await DocumentRepository(session).list_by_chat(chat_id)
            return [self._to_response(doc) for doc in documents]

    async def get_file(self, *, user_id: UUID, document_id: UUID) -> DocumentResponse:
        async with self._uow as session:
            document = await DocumentRepository(session).get_user_document(
                document_id=document_id, user_id=user_id
            )
            if document is None:
                raise NotFoundError("Документ не найден")
            return self._to_response(document)

    async def delete_file(self, *, user_id: UUID, document_id: UUID) -> None:
        async with self._uow as session:
            doc_repo = DocumentRepository(session)
            document = await doc_repo.get_user_document(
                document_id=document_id, user_id=user_id
            )
            if document is None:
                raise NotFoundError("Документ не найден")
            chat_id = document.chat_id
            previous_status = document.status
            previous_error = document.error_message
            await doc_repo.update_status(
                document_id=document_id,
                status=FilePreprocessingStatus.DELETING,
                error_message=previous_error,
            )

        try:
            await self._temporal.start_workflow(
                DeleteDocumentWorkflow.run,
                DeleteDocumentWorkflowInput(
                    chat_id=chat_id,
                    document_id=document_id,
                    ingestion_workflow_id=self._ingestion_workflow_id(document_id),
                ),
                id=f"delete-document-{document_id}",
                task_queue=self._temporal_cfg.task_queue,
            )
        except Exception as exc:
            logger.error(
                "delete_workflow_start_failed",
                document_id=str(document_id),
                error=str(exc),
            )
            async with self._uow as session:
                await DocumentRepository(session).update_status(
                    document_id=document_id,
                    status=previous_status,
                    error_message=previous_error,
                )
            raise

        logger.info(
            "document_deletion_scheduled",
            document_id=str(document_id),
            chat_id=str(chat_id),
        )

    def _validate_file(self, filename: str, data: bytes) -> str:
        safe_name = Path(filename).name.strip()
        if not safe_name:
            raise InvalidFileError("Имя файла не может быть пустым")

        ext = Path(safe_name).suffix.lower()
        if ext not in SUPPORTED_EXTENSIONS:
            supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
            raise InvalidFileError(
                f"Неподдерживаемый формат файла '{ext or safe_name}'. Доступны: {supported}"
            )

        if not data:
            raise InvalidFileError("Файл пуст")

        if len(data) > self._ingestion_cfg.max_file_size_bytes:
            raise FileTooLargeError(
                f"Размер файла превышает лимит ({self._ingestion_cfg.max_file_size_bytes} байт)"
            )

        return safe_name

    async def _ensure_user_chat(self, *, chat_id: UUID, user_id: UUID) -> None:
        async with self._uow as session:
            chat_repo = ChatRepository(session)
            chat = await chat_repo.get_user_chat(chat_id=chat_id, user_id=user_id)
            if chat is None:
                raise NotFoundError("Чат не найден")

    @staticmethod
    def _ingestion_workflow_id(document_id: UUID) -> str:
        return f"ingest-document-{document_id}"

    @staticmethod
    def _to_response(document: Document) -> DocumentResponse:
        return DocumentResponse(
            id=document.id,
            chat_id=document.chat_id,
            filename=document.filename,
            file_size_bytes=document.file_size_bytes,
            status=document.status,
            error_message=document.error_message,
            created_at=document.created_at,
        )
