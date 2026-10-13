from litestar import Controller, post
from litestar.di import Provide
from litestar.exceptions import NotAuthorizedException
from litestar.types import Dependencies

from src.orm.engine import async_session_maker
from src.orm.unit_of_work import AsyncUnitOfWork
from src.schemas.auth import AuthPayload, RefreshPayload, TokenResponse
from src.services.auth import AuthService


async def provide_auth_service() -> AuthService:
    async_uow = AsyncUnitOfWork(async_session_maker)
    return AuthService(async_uow)


class AuthController(Controller):
    path = "/api/v1/auth"

    dependencies: Dependencies = {
        "auth_service": Provide(provide_auth_service),
    }

    @post("/register")
    async def register(
        self, data: AuthPayload, auth_service: AuthService
    ) -> TokenResponse:
        """Создает юзера и сразу отдает пару токенов."""
        user = await auth_service.create_user(data.email, data.password)
        return await auth_service.issue_tokens(user.id)

    @post("/login")
    async def login(
        self, data: AuthPayload, auth_service: AuthService
    ) -> TokenResponse:
        """Проверяет пароль и отдает токены."""
        user = await auth_service.authenticate(data.email, data.password)
        if not user:
            raise NotAuthorizedException("Неверный email или пароль")
        return await auth_service.issue_tokens(user.id)

    @post("/refresh")
    async def refresh_token(
        self, data: RefreshPayload, auth_service: AuthService
    ) -> TokenResponse:
        """Принимает refresh-токен и отдает новую пару токенов."""
        user_id = await auth_service.verify_refresh_token(data.refresh_token)
        if not user_id:
            raise NotAuthorizedException("Невалидный или истёкший refresh-токен")

        return await auth_service.issue_tokens(user_id)
