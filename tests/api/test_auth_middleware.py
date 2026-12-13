import datetime
import uuid
from unittest.mock import AsyncMock, MagicMock

import jwt
import pytest
from litestar import Request, get
from litestar.exceptions import NotAuthorizedException
from litestar.status_codes import HTTP_401_UNAUTHORIZED
from litestar.testing import create_test_client

from src.api.app import app
from src.api.middlewares.auth import JWTAuthenticationMiddleware
from src.settings.auth import auth_settings

_SECRET = auth_settings.secret_key
_ALGO = auth_settings.algorithm


def _access_token(user_id: str | None = None) -> str:
    uid = user_id or str(uuid.uuid4())
    now = datetime.datetime.now(datetime.UTC)
    return jwt.encode(
        {"sub": uid, "exp": now + datetime.timedelta(minutes=15), "type": "access"},
        _SECRET,
        algorithm=_ALGO,
    )


def _connection(auth_header: str | None) -> MagicMock:
    conn = MagicMock()
    conn.headers = {"Authorization": auth_header} if auth_header else {}
    return conn


@pytest.fixture
def middleware():
    return JWTAuthenticationMiddleware(app=AsyncMock())


async def test_middleware_returns_auth_result_for_valid_bearer(middleware):
    user_id = str(uuid.uuid4())
    token = _access_token(user_id)

    result = await middleware.authenticate_request(_connection("Bearer " + token))

    assert result.user == user_id


async def test_middleware_accepts_lowercase_bearer_scheme(middleware):
    token = _access_token()

    result = await middleware.authenticate_request(_connection("bearer " + token))

    assert result.user is not None


async def test_middleware_raises_when_authorization_header_missing(middleware):
    with pytest.raises(NotAuthorizedException):
        await middleware.authenticate_request(_connection(None))


async def test_middleware_raises_for_non_bearer_scheme(middleware):
    token = _access_token()

    with pytest.raises(NotAuthorizedException):
        await middleware.authenticate_request(_connection("Basic " + token))


async def test_middleware_raises_when_token_part_is_empty(middleware):
    with pytest.raises(NotAuthorizedException):
        await middleware.authenticate_request(_connection("Bearer "))


async def test_middleware_raises_for_expired_token(middleware):
    expired = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "exp": datetime.datetime.now(datetime.UTC) - datetime.timedelta(seconds=1),
            "type": "access",
        },
        _SECRET,
        algorithm=_ALGO,
    )

    with pytest.raises(NotAuthorizedException):
        await middleware.authenticate_request(_connection("Bearer " + expired))


async def test_middleware_raises_for_garbage_token(middleware):
    with pytest.raises(NotAuthorizedException):
        await middleware.authenticate_request(_connection("Bearer this.is.garbage"))


async def test_middleware_raises_when_token_type_is_refresh(middleware):
    refresh = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "exp": datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=7),
            "type": "refresh",
        },
        _SECRET,
        algorithm=_ALGO,
    )

    with pytest.raises(NotAuthorizedException):
        await middleware.authenticate_request(_connection("Bearer " + refresh))


def test_unauthorized_connection():
    @get("/protected")
    async def protected(request: Request) -> str:
        return str(request.user)

    with create_test_client(
        route_handlers=[protected],
        middleware=app.middleware,
    ) as client:
        response = client.get("/protected")

    assert response.status_code == HTTP_401_UNAUTHORIZED
