import asyncio

import httpx
import structlog
from aioboto3 import Session
from qdrant_client import AsyncQdrantClient
from temporalio.client import Client
from temporalio.worker import Worker

from src.activities.ingestion import IngestionActivities
from src.clients import MLClient, QdrantStore, S3Storage
from src.logger import setup_logging
from src.services.rag.parser import DocumentParser
from src.settings import (
    ml_service_settings,
    qdrant_settings,
    s3_settings,
    temporal_settings,
)
from src.workflows import msgspec_data_converter

setup_logging()
logger = structlog.get_logger(__name__)


async def run_worker() -> None:
    logger.info("heavy_worker_connecting", host=temporal_settings.host)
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
        await qdrant_store.ensure_collection()

        async with (
            httpx.AsyncClient(
                base_url=ml_service_settings.url.rstrip("/"),
                timeout=ml_service_settings.timeout_seconds,
            ) as ml_http_client,
            Session().client(
                "s3",
                endpoint_url=s3_settings.url,
                aws_access_key_id=s3_settings.access_key_id,
                aws_secret_access_key=s3_settings.secret_access_key,
            ) as s3_client,
        ):
            ingestion_activities = IngestionActivities(
                s3=S3Storage(s3_client, s3_settings.bucket),
                qdrant=qdrant_store,
                ml=MLClient(ml_http_client),
                parser=DocumentParser(),
            )

            worker = Worker(
                client,
                task_queue=temporal_settings.heavy_task_queue,
                activities=[
                    ingestion_activities.extract_document,
                    ingestion_activities.embed_and_index_document,
                ],
                max_concurrent_activities=2,
            )
            logger.info(
                "heavy_worker_started",
                task_queue=temporal_settings.heavy_task_queue,
            )
            await worker.run()
    finally:
        await qdrant_client.close()


if __name__ == "__main__":
    try:
        asyncio.run(run_worker())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Воркер остановлен пользователем.")
