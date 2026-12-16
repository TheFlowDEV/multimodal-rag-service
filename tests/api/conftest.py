from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from litestar.connection import ASGIConnection
from litestar.middleware.authentication import (
    AbstractAuthenticationMiddleware,
    AuthenticationResult,
)
from litestar.testing import TestClient
from pytest import fixture

from src.api.app import app

TEST_USER_ID = uuid4()


class FakeAuthMiddleware(AbstractAuthenticationMiddleware):
    async def authenticate_request(
        self, connection: ASGIConnection
    ) -> AuthenticationResult:
        return AuthenticationResult(user=str(TEST_USER_ID), auth=None)


@fixture
def test_client():
    mock_s3_client = AsyncMock()
    mock_s3_cm = AsyncMock()
    mock_s3_cm.__aenter__.return_value = mock_s3_client

    mock_session = MagicMock()
    mock_session.client.return_value = mock_s3_cm

    mock_qdrant_client = AsyncMock()
    mock_qdrant_client.collection_exists.return_value = True
    mock_llm_client = AsyncMock()
    mock_ml_client = AsyncMock()

    with (
        patch("src.api.lifespan.AsyncQdrantClient", return_value=mock_qdrant_client),
        patch("src.api.lifespan.LLMClient", return_value=mock_llm_client),
        patch("src.api.lifespan.MLClient", return_value=mock_ml_client),
        patch(
            "src.api.lifespan.Client.connect",
            new=AsyncMock(return_value=AsyncMock()),
        ),
        patch("src.api.lifespan.Session", return_value=mock_session),
        TestClient(app) as client,
    ):
        yield client
