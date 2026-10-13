from litestar.connection import ASGIConnection
from litestar.exceptions import NotAuthorizedException
from litestar.middleware.authentication import (
    AbstractAuthenticationMiddleware,
    AuthenticationResult,
)

from src.exceptions import TokenError
from src.utils.auth import decode_and_verify_token


class JWTAuthenticationMiddleware(AbstractAuthenticationMiddleware):
    async def authenticate_request(
        self, connection: ASGIConnection
    ) -> AuthenticationResult:
        auth_header = connection.headers.get("Authorization")
        if not auth_header:
            raise NotAuthorizedException("Заголовок Authorization отсутствует")

        scheme, _, token = auth_header.partition(" ")
        if scheme.lower() != "bearer" or not token:
            raise NotAuthorizedException(
                "Неверная схема авторизации (ожидается Bearer <токен>)"
            )

        try:
            user_id = decode_and_verify_token(token=token, expected_type="access")
        except TokenError as e:
            raise NotAuthorizedException(str(e))

        if not user_id:
            raise NotAuthorizedException(
                "Токен не содержит идентификатора пользователя"
            )

        return AuthenticationResult(user=user_id, auth=None)
