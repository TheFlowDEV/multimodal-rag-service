import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from io import BytesIO

import structlog
from aioboto3 import Session
from litestar import Litestar, get, post
from litestar.datastructures import State
from litestar.status_codes import HTTP_200_OK
from PIL import Image

from src.clients.s3 import S3Storage
from src.logger import get_litestar_logging_config, setup_logging
from src.schemas.ml import (
    EmbeddingsResponse,
    EmbedImagesRequest,
    EmbedTextsRequest,
    RerankRequest,
    RerankResponse,
)
from src.services.rag.embeddings import FastEmbedder
from src.services.rag.reranker import CrossEncoderReranker
from src.settings import reranker_settings, s3_settings

setup_logging()
logger = structlog.get_logger(__name__)


@asynccontextmanager
async def ml_lifespan(app: Litestar) -> AsyncGenerator[None]:
    embedder = FastEmbedder()
    reranker = CrossEncoderReranker()

    logger.info("ml_service_warmup_started")
    await asyncio.to_thread(embedder.warmup)
    if reranker_settings.enabled:
        await asyncio.to_thread(reranker.warmup)
    logger.info("ml_service_warmup_completed")

    async with Session().client(
        "s3",
        endpoint_url=s3_settings.url,
        aws_access_key_id=s3_settings.access_key_id,
        aws_secret_access_key=s3_settings.secret_access_key,
    ) as s3_client:
        app.state.embedder = embedder
        app.state.reranker = reranker
        app.state.s3 = S3Storage(s3_client, s3_settings.bucket)
        yield


def _decode_rgb_images(raw_images: list[bytes]) -> list[Image.Image]:
    decoded: list[Image.Image] = []
    for raw_bytes in raw_images:
        with Image.open(BytesIO(raw_bytes)) as img:
            decoded.append(img.convert("RGB"))
    return decoded


@get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@post("/embed/texts", status_code=HTTP_200_OK)
async def embed_texts(data: EmbedTextsRequest, state: State) -> EmbeddingsResponse:
    if not data.texts:
        return EmbeddingsResponse(vectors=[])
    embedder: FastEmbedder = state.embedder
    vectors = await asyncio.to_thread(embedder.embed_texts, data.texts)
    return EmbeddingsResponse(vectors=vectors)


@post("/embed/image-queries", status_code=HTTP_200_OK)
async def embed_image_queries(
    data: EmbedTextsRequest, state: State
) -> EmbeddingsResponse:
    if not data.texts:
        return EmbeddingsResponse(vectors=[])
    embedder: FastEmbedder = state.embedder
    vectors = await asyncio.to_thread(embedder.embed_image_queries, data.texts)
    return EmbeddingsResponse(vectors=vectors)


@post("/embed/images", status_code=HTTP_200_OK)
async def embed_images(data: EmbedImagesRequest, state: State) -> EmbeddingsResponse:
    if not data.s3_keys:
        return EmbeddingsResponse(vectors=[])
    embedder: FastEmbedder = state.embedder
    s3: S3Storage = state.s3
    raw_images = list(await asyncio.gather(*(s3.download(key) for key in data.s3_keys)))
    pil_images = await asyncio.to_thread(_decode_rgb_images, raw_images)
    vectors = await asyncio.to_thread(embedder.embed_images, pil_images)
    return EmbeddingsResponse(vectors=vectors)


@post("/rerank", status_code=HTTP_200_OK)
async def rerank(data: RerankRequest, state: State) -> RerankResponse:
    if not data.documents:
        return RerankResponse(scores=[])
    reranker: CrossEncoderReranker = state.reranker
    scores = await asyncio.to_thread(reranker.score, data.query, data.documents)
    return RerankResponse(scores=scores)


app = Litestar(
    route_handlers=[health, embed_texts, embed_image_queries, embed_images, rerank],
    lifespan=[ml_lifespan],
    logging_config=get_litestar_logging_config(),
)
