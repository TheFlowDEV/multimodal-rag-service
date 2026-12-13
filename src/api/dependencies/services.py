from src.orm.engine import async_session_maker
from src.orm.unit_of_work import AsyncUnitOfWork
from src.services.auth import AuthService


async def provide_auth_service() -> AuthService:
    async_uow = AsyncUnitOfWork(async_session_maker)
    return AuthService(async_uow)
