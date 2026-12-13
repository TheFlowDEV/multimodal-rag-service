import asyncio

import structlog
from temporalio.client import Client
from temporalio.worker import Worker

from src.logger import setup_logging
from src.settings.temporal import temporal_settings

setup_logging()
logger = structlog.get_logger()


async def run_worker():
    logger.info(f"Подключение к серверу Temporal: {temporal_settings.host}")
    client = await Client.connect(temporal_settings.host)

    worker = Worker(
        client,
        task_queue=temporal_settings.heavy_task_queue,
        workflows=[],
        activities=[],
    )
    await worker.run()


if __name__ == "__main__":
    try:
        asyncio.run(run_worker())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Воркер остановлен пользователем.")
