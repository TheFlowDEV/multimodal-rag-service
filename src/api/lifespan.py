from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from aioboto3 import Session
from litestar import Litestar
from qdrant_client import AsyncQdrantClient
from temporalio.client import Client

from src.clients import QdrantStore, S3Storage
from src.settings import qdrant_settings, s3_settings, temporal_settings


@asynccontextmanager
async def infra_lifespan(app: Litestar) -> AsyncGenerator[None]:
    qdrant_client = AsyncQdrantClient(url=qdrant_settings.url)
    temporal = await Client.connect(temporal_settings.host)

    async with Session().client(
        "s3",
        endpoint_url=s3_settings.url,
        aws_access_key_id=s3_settings.access_key_id,
        aws_secret_access_key=s3_settings.secret_access_key,
    ) as s3_client:
        qdrant_store = QdrantStore(
            qdrant_client, qdrant_settings.collection, qdrant_settings.vector_size
        )
        await qdrant_store.ensure_collection()
        app.state.qdrant = qdrant_store
        app.state.s3 = S3Storage(s3_client, s3_settings.bucket)
        app.state.temporal = temporal
        yield

    await qdrant_client.close()
