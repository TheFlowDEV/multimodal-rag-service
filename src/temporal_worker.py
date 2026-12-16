import asyncio

import structlog
from temporalio.client import Client
from temporalio.worker import Worker

from src.logger import setup_logging
from src.orm.engine import async_session_maker, engine
from src.settings.temporal import temporal_settings
from src.workflows import DocumentIngestionWorkflow, msgspec_data_converter
from src.workflows.activities.document import DocumentActivities

setup_logging()
logger = structlog.get_logger(__name__)


async def run_worker() -> None:
    logger.info("temporal_worker_connecting", host=temporal_settings.host)
    client = await Client.connect(
        temporal_settings.host,
        data_converter=msgspec_data_converter,
    )
    document_activities = DocumentActivities(async_session_maker)

    worker = Worker(
        client,
        task_queue=temporal_settings.task_queue,
        workflows=[DocumentIngestionWorkflow],
        activities=[document_activities.update_document_status],
    )
    try:
        logger.info("temporal_worker_started", task_queue=temporal_settings.task_queue)
        await worker.run()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    try:
        asyncio.run(run_worker())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Воркер остановлен пользователем.")
