import structlog
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio import activity

from src.orm.unit_of_work import AsyncUnitOfWork
from src.repositories.document import DocumentRepository
from src.schemas.ingestion import UpdateDocumentStatusInput

logger = structlog.get_logger(__name__)


class DocumentActivities:
    def __init__(self, session_maker: async_sessionmaker[AsyncSession]) -> None:
        self._session_maker = session_maker

    @activity.defn(name="update_document_status")
    async def update_document_status(self, params: UpdateDocumentStatusInput) -> None:
        async with AsyncUnitOfWork(self._session_maker) as session:
            repo = DocumentRepository(session)
            await repo.update_status(
                document_id=params.document_id,
                status=params.status,
                error_message=params.error_message,
            )

        logger.info(
            "document_status_updated",
            document_id=str(params.document_id),
            status=params.status.value,
        )
