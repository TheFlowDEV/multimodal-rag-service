from temporalio.client import Client

from src.clients.s3 import S3Storage
from src.orm.engine import async_session_maker
from src.orm.unit_of_work import AsyncUnitOfWork
from src.services.auth import AuthService
from src.services.file import FileService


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
