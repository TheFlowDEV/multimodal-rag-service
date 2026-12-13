from unittest.mock import AsyncMock

import pytest
from litestar.di import Provide
from litestar.status_codes import (
    HTTP_201_CREATED,
    HTTP_204_NO_CONTENT,
    HTTP_401_UNAUTHORIZED,
    HTTP_404_NOT_FOUND,
    HTTP_409_CONFLICT,
)
from litestar.testing import create_test_client

from src.api.app import app_error_handler
from src.api.routers import AuthController
from src.exceptions import (
    AppError,
    NotFoundError,
    TokenError,
    UserAlreadyRegistered,
    WrongPasswordError,
)
from src.schemas.auth import TokenResponse, UserPayload
from src.services.auth import AuthService


@pytest.fixture
def mock_auth_service():
    return AsyncMock(spec=AuthService)


@pytest.fixture
def client(mock_auth_service, monkeypatch):
    monkeypatch.setattr(
        AuthController,
        "dependencies",
        {"auth_service": Provide(lambda: mock_auth_service, sync_to_thread=False)},
    )
    with create_test_client(
        route_handlers=[AuthController],
        exception_handlers={AppError: app_error_handler},
    ) as test_client:
        yield test_client


def test_register_returns_tokens_on_success(client, mock_auth_service):
    user_payload = UserPayload(id="11111111-1111-1111-1111-111111111111")
    tokens = TokenResponse(access_token="acc.tok", refresh_token="ref.tok")
    mock_auth_service.create_user.return_value = user_payload
    mock_auth_service.issue_tokens.return_value = tokens

    response = client.post(
        "/api/v1/auth/register",
        json={"email": "new@example.com", "password": "password123"},
    )

    assert response.status_code == HTTP_201_CREATED
    assert response.json()["access_token"] == tokens.access_token
    assert response.json()["token_type"] == "Bearer"
    mock_auth_service.create_user.assert_awaited_once_with(
        "new@example.com", "password123"
    )
    mock_auth_service.issue_tokens.assert_awaited_once_with(user_payload.id)


def test_register_returns_conflict_when_email_taken(client, mock_auth_service):
    mock_auth_service.create_user.side_effect = UserAlreadyRegistered(
        "Email already taken"
    )

    response = client.post(
        "/api/v1/auth/register",
        json={"email": "taken@example.com", "password": "password123"},
    )

    assert response.status_code == HTTP_409_CONFLICT
    assert response.json()["detail"] == "Email already taken"


def test_register_rejects_invalid_email(client):
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "not-an-email", "password": "password123"},
    )

    assert response.status_code >= 400


def test_register_rejects_short_password(client):
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "user@example.com", "password": "123"},
    )

    assert response.status_code >= 400


def test_login_returns_tokens_on_success(client, mock_auth_service):
    user_payload = UserPayload(id="11111111-1111-1111-1111-111111111111")
    tokens = TokenResponse(access_token="acc.tok", refresh_token="ref.tok")
    mock_auth_service.authenticate.return_value = user_payload
    mock_auth_service.issue_tokens.return_value = tokens

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "user@example.com", "password": "password123"},
    )

    assert response.status_code == HTTP_201_CREATED
    assert response.json()["access_token"] == tokens.access_token
    mock_auth_service.authenticate.assert_awaited_once_with(
        "user@example.com", "password123"
    )
    mock_auth_service.issue_tokens.assert_awaited_once_with(user_payload.id)


def test_login_returns_not_found_when_user_missing(client, mock_auth_service):
    mock_auth_service.authenticate.side_effect = NotFoundError("User not found")

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "ghost@example.com", "password": "password123"},
    )

    assert response.status_code == HTTP_404_NOT_FOUND
    assert response.json()["detail"] == "User not found"


def test_login_returns_unauthorized_when_password_wrong(client, mock_auth_service):
    mock_auth_service.authenticate.side_effect = WrongPasswordError("Wrong password")

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "user@example.com", "password": "wrongpassword"},
    )

    assert response.status_code == HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Wrong password"


def test_login_returns_unauthorized_when_authenticate_returns_none(
    client, mock_auth_service
):
    mock_auth_service.authenticate.return_value = None

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "user@example.com", "password": "password123"},
    )

    assert response.status_code == HTTP_401_UNAUTHORIZED


def test_refresh_returns_tokens_on_success(client, mock_auth_service):
    tokens = TokenResponse(access_token="new.acc.tok", refresh_token="new.ref.tok")
    mock_auth_service.refresh_tokens.return_value = tokens

    response = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": "valid-refresh-token"},
    )

    assert response.status_code == HTTP_201_CREATED
    assert response.json()["access_token"] == tokens.access_token
    mock_auth_service.refresh_tokens.assert_awaited_once_with("valid-refresh-token")


def test_refresh_returns_unauthorized_for_invalid_token(client, mock_auth_service):
    mock_auth_service.refresh_tokens.side_effect = TokenError("Token invalid")

    response = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": "bogus-token"},
    )

    assert response.status_code == HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Token invalid"


def test_logout_returns_no_content_on_success(client, mock_auth_service):
    response = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": "valid-refresh-token"},
    )

    assert response.status_code == HTTP_204_NO_CONTENT
    mock_auth_service.logout.assert_awaited_once_with("valid-refresh-token")


def test_logout_returns_unauthorized_for_invalid_token(client, mock_auth_service):
    mock_auth_service.logout.side_effect = TokenError("Token invalid")

    response = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": "bogus-token"},
    )

    assert response.status_code == HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Token invalid"
