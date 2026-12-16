from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import httpx
from aioboto3 import Session
from litestar import Litestar
from qdrant_client import AsyncQdrantClient
from temporalio.client import Client

from src.clients import LLMClient, MLClient, QdrantStore, S3Storage
from src.settings import (
    ml_service_settings,
    qdrant_settings,
    s3_settings,
    temporal_settings,
)
from src.workflows import msgspec_data_converter


@asynccontextmanager
async def infra_lifespan(app: Litestar) -> AsyncGenerator[None]:
    qdrant_client = AsyncQdrantClient(url=qdrant_settings.url)
    llm_client = LLMClient()
    temporal = await Client.connect(
        temporal_settings.host,
        data_converter=msgspec_data_converter,
    )

    try:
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
            qdrant_store = QdrantStore(
                client=qdrant_client,
                collection=qdrant_settings.collection,
                text_vector_size=qdrant_settings.text_vector_size,
                image_vector_size=qdrant_settings.image_vector_size,
            )
            await qdrant_store.ensure_collection()
            app.state.qdrant = qdrant_store
            app.state.s3 = S3Storage(s3_client, s3_settings.bucket)
            app.state.temporal = temporal
            app.state.llm = llm_client
            app.state.ml = MLClient(ml_http_client)
            yield
    finally:
        await llm_client.close()
        await qdrant_client.close()
