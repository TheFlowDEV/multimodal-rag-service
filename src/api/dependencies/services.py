from temporalio.client import Client

from src.clients.llm import LLMClient
from src.clients.qdrant import QdrantStore
from src.clients.s3 import S3Storage
from src.orm.engine import async_session_maker
from src.orm.unit_of_work import AsyncUnitOfWork
from src.services.auth import AuthService
from src.services.chat import ChatService
from src.services.file import FileService
from src.services.rag.embeddings import FastEmbedder
from src.services.rag.reranker import CrossEncoderReranker


async def provide_auth_service() -> AuthService:
    async_uow = AsyncUnitOfWork(async_session_maker)
    return AuthService(async_uow)


async def provide_file_service(
    s3: S3Storage,
    temporal: Client,
) -> FileService:
    async_uow = AsyncUnitOfWork(async_session_maker)
    return FileService(
        uow=async_uow,
        s3=s3,
        temporal=temporal,
    )


async def provide_chat_service(
    s3: S3Storage,
    qdrant: QdrantStore,
    temporal: Client,
    llm: LLMClient,
    embedder: FastEmbedder,
    reranker: CrossEncoderReranker,
) -> ChatService:
    async_uow = AsyncUnitOfWork(async_session_maker)
    return ChatService(
        uow=async_uow,
        s3=s3,
        qdrant=qdrant,
        temporal=temporal,
        llm=llm,
        embedder=embedder,
        reranker=reranker,
    )
