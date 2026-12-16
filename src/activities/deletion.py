from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio import activity
from temporalio.client import Client
from temporalio.service import RPCError, RPCStatusCode

from src.clients.qdrant import QdrantStore
from src.clients.s3 import S3Storage
from src.orm.unit_of_work import AsyncUnitOfWork
from src.repositories.chat import ChatRepository
from src.repositories.document import DocumentRepository
from src.schemas.deletion import (
    DeleteChatDbInput,
    DeleteChatQdrantInput,
    DeleteDocumentDbInput,
    DeleteDocumentQdrantInput,
    DeleteS3PrefixInput,
    ListActiveChatDocumentsInput,
    TerminateWorkflowInput,
)

logger = structlog.get_logger(__name__)

_ALREADY_STOPPED_CODES = frozenset(
    {RPCStatusCode.NOT_FOUND, RPCStatusCode.FAILED_PRECONDITION}
)


class DeletionActivities:
    def __init__(
        self,
        session_maker: async_sessionmaker[AsyncSession],
        s3: S3Storage,
        qdrant: QdrantStore,
        temporal: Client,
    ) -> None:
        self._session_maker = session_maker
        self._s3 = s3
        self._qdrant = qdrant
        self._temporal = temporal

    @activity.defn(name="list_active_chat_documents")
    async def list_active_chat_documents(
        self, params: ListActiveChatDocumentsInput
    ) -> list[UUID]:
        async with AsyncUnitOfWork(self._session_maker) as session:
            return await DocumentRepository(session).list_active_ingestion_ids(
                params.chat_id
            )

    @activity.defn(name="terminate_workflow")
    async def terminate_workflow(self, params: TerminateWorkflowInput) -> None:
        handle = self._temporal.get_workflow_handle(params.workflow_id)
        try:
            await handle.terminate(reason=params.reason)
            logger.info("workflow_terminated", workflow_id=params.workflow_id)
        except RPCError as exc:
            if exc.status in _ALREADY_STOPPED_CODES:
                logger.info(
                    "workflow_already_stopped",
                    workflow_id=params.workflow_id,
                    status=str(exc.status),
                )
                return
            raise

    @activity.defn(name="delete_document_vectors")
    async def delete_document_vectors(self, params: DeleteDocumentQdrantInput) -> None:
        await self._qdrant.delete_by_document(params.document_id)
        logger.info("document_vectors_deleted", document_id=str(params.document_id))

    @activity.defn(name="delete_chat_vectors")
    async def delete_chat_vectors(self, params: DeleteChatQdrantInput) -> None:
        await self._qdrant.delete_by_chat(params.chat_id)
        logger.info("chat_vectors_deleted", chat_id=str(params.chat_id))

    @activity.defn(name="delete_s3_prefix")
    async def delete_s3_prefix(self, params: DeleteS3PrefixInput) -> None:
        await self._s3.delete_prefix(params.prefix)
        logger.info("s3_prefix_deleted", prefix=params.prefix)

    @activity.defn(name="delete_document_record")
    async def delete_document_record(self, params: DeleteDocumentDbInput) -> None:
        async with AsyncUnitOfWork(self._session_maker) as session:
            await DocumentRepository(session).delete_by_id(params.document_id)
        logger.info("document_record_deleted", document_id=str(params.document_id))

    @activity.defn(name="delete_chat_record")
    async def delete_chat_record(self, params: DeleteChatDbInput) -> None:
        async with AsyncUnitOfWork(self._session_maker) as session:
            await ChatRepository(session).delete_by_id(params.chat_id)
        logger.info("chat_record_deleted", chat_id=str(params.chat_id))
