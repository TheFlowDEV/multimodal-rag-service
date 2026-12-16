from litestar import Controller, post
from litestar.di import Provide
from litestar.exceptions import NotAuthorizedException
from litestar.status_codes import HTTP_204_NO_CONTENT
from litestar.types import Dependencies

from src.api.dependencies.services import provide_auth_service
from src.schemas.auth import AuthPayload, RefreshPayload, TokenResponse
from src.services.auth import AuthService


class AuthController(Controller):
    path = "/api/v1/auth"
    security = []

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
        return await auth_service.refresh_tokens(data.refresh_token)

    @post("/logout", status_code=HTTP_204_NO_CONTENT)
    async def logout(self, data: RefreshPayload, auth_service: AuthService) -> None:
        """Отзывает refresh-токен пользователя."""
        await auth_service.logout(data.refresh_token)
