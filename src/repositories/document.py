from uuid import UUID

from sqlalchemy import update

from src.choices import FilePreprocessingStatus
from src.orm.models import Document
from src.repositories.base import BaseRepository


class DocumentRepository(BaseRepository[Document]):
    model = Document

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
