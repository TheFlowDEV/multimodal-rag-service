import asyncio

import structlog
from aioboto3 import Session
from qdrant_client import AsyncQdrantClient
from temporalio.client import Client
from temporalio.worker import Worker

from src.clients import QdrantStore, S3Storage
from src.logger import setup_logging
from src.orm.engine import async_session_maker, engine
from src.settings import qdrant_settings, s3_settings, temporal_settings
from src.workflows import (
    DeleteChatWorkflow,
    DeleteDocumentWorkflow,
    DocumentIngestionWorkflow,
    msgspec_data_converter,
)
from src.workflows.activities import DeletionActivities, DocumentActivities

setup_logging()
logger = structlog.get_logger(__name__)


async def run_worker() -> None:
    logger.info("temporal_worker_connecting", host=temporal_settings.host)
    client = await Client.connect(
        temporal_settings.host,
        data_converter=msgspec_data_converter,
    )
    qdrant_client = AsyncQdrantClient(url=qdrant_settings.url)

    try:
        qdrant_store = QdrantStore(
            client=qdrant_client,
            collection=qdrant_settings.collection,
            text_vector_size=qdrant_settings.text_vector_size,
            image_vector_size=qdrant_settings.image_vector_size,
        )
        document_activities = DocumentActivities(async_session_maker)

        async with Session().client(
            "s3",
            endpoint_url=s3_settings.url,
            aws_access_key_id=s3_settings.access_key_id,
            aws_secret_access_key=s3_settings.secret_access_key,
        ) as s3_client:
            s3_storage = S3Storage(s3_client, s3_settings.bucket)
            deletion_activities = DeletionActivities(
                session_maker=async_session_maker,
                s3=s3_storage,
                qdrant=qdrant_store,
                temporal=client,
            )

            worker = Worker(
                client,
                task_queue=temporal_settings.task_queue,
                workflows=[
                    DocumentIngestionWorkflow,
                    DeleteDocumentWorkflow,
                    DeleteChatWorkflow,
                ],
                activities=[
                    document_activities.update_document_status,
                    deletion_activities.list_active_chat_documents,
                    deletion_activities.terminate_workflow,
                    deletion_activities.delete_document_vectors,
                    deletion_activities.delete_chat_vectors,
                    deletion_activities.delete_s3_prefix,
                    deletion_activities.delete_document_record,
                    deletion_activities.delete_chat_record,
                ],
            )
            logger.info(
                "temporal_worker_started", task_queue=temporal_settings.task_queue
            )
            await worker.run()
    finally:
        await qdrant_client.close()
        await engine.dispose()


if __name__ == "__main__":
    try:
        asyncio.run(run_worker())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Воркер остановлен пользователем.")
