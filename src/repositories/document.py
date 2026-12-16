from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import delete, select, update

from src.choices import ChatStatus, FilePreprocessingStatus
from src.orm.models import Chat, Document
from src.repositories.base import BaseRepository


class DocumentRepository(BaseRepository[Document]):
    model = Document

    async def create(
        self,
        *,
        document_id: UUID,
        chat_id: UUID,
        filename: str,
        file_s3_key: str,
        file_size_bytes: int,
        status: FilePreprocessingStatus = FilePreprocessingStatus.PENDING,
    ) -> Document:
        document = Document(
            id=document_id,
            chat_id=chat_id,
            filename=filename,
            file_s3_key=file_s3_key,
            file_size_bytes=file_size_bytes,
            status=status,
        )
        return await self.add(document)

    async def get_user_document(
        self, *, document_id: UUID, user_id: UUID
    ) -> Document | None:
        stmt = (
            select(Document)
            .join(Chat, Document.chat_id == Chat.id)
            .where(
                Document.id == document_id,
                Document.status != FilePreprocessingStatus.DELETING,
                Chat.user_id == user_id,
                Chat.status == ChatStatus.ACTIVE,
            )
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_chat(self, chat_id: UUID) -> Sequence[Document]:
        stmt = (
            select(Document)
            .where(
                Document.chat_id == chat_id,
                Document.status != FilePreprocessingStatus.DELETING,
            )
            .order_by(Document.created_at.desc())
        )
        result = await self._session.execute(stmt)
        return result.scalars().all()

    async def update_status(
        self,
        document_id: UUID,
        status: FilePreprocessingStatus,
        error_message: str | None = None,
    ) -> None:
        stmt = (
            update(Document)
            .where(Document.id == document_id)
            .values(status=status, error_message=error_message)
        )
        await self._session.execute(stmt)

    async def list_active_ingestion_ids(self, chat_id: UUID) -> list[UUID]:
        stmt = select(Document.id).where(
            Document.chat_id == chat_id,
            Document.status.in_(
                [FilePreprocessingStatus.PENDING, FilePreprocessingStatus.PROCESSING]
            ),
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def delete_by_id(self, document_id: UUID) -> None:
        stmt = delete(Document).where(Document.id == document_id)
        await self._session.execute(stmt)
