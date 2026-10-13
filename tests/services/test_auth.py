import datetime
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from argon2.exceptions import VerifyMismatchError

from src.exceptions import (
    NotFoundError,
    TokenError,
    UserAlreadyRegistered,
    WrongPasswordError,
)
from src.orm.models import RefreshToken, User
from src.schemas.auth import TokenResponse, UserPayload
from src.services.auth import AuthService
from src.utils.auth import decode_and_verify_token


@pytest.fixture
def mock_session():
    return AsyncMock()


@pytest.fixture
def mock_uow(mock_session):
    uow = MagicMock()
    uow.__aenter__ = AsyncMock(return_value=mock_session)
    uow.__aexit__ = AsyncMock(return_value=None)
    return uow


@pytest.fixture
def auth_service(mock_uow):
    return AuthService(uow=mock_uow)


async def test_create_user_returns_payload_for_new_email(auth_service):
    user = User(email="user@example.com", password_hash="hash")
    user.id = uuid.uuid4()

    with patch("src.services.auth.UserRepository") as repo:
        repo.return_value.get_by_email = AsyncMock(return_value=None)
        repo.return_value.create = AsyncMock(return_value=user)

        result = await auth_service.create_user("user@example.com", "password123")

    assert isinstance(result, UserPayload)
    assert result.id == str(user.id)


async def test_create_user_raises_when_email_taken(auth_service):
    existing_user = User(email="user@example.com", password_hash="hash")

    with patch("src.services.auth.UserRepository") as repo:
        repo.return_value.get_by_email = AsyncMock(return_value=existing_user)

        with pytest.raises(UserAlreadyRegistered):
            await auth_service.create_user("user@example.com", "password123")


async def test_create_user_hashes_password_before_storing(auth_service):
    user = User(email="user@example.com", password_hash="hash")

    with patch("src.services.auth.UserRepository") as repo:
        repo.return_value.get_by_email = AsyncMock(return_value=None)
        repo.return_value.create = AsyncMock(return_value=user)

        await auth_service.create_user("user@example.com", "supersecret")

        stored_hash = repo.return_value.create.call_args.kwargs["password_hash"]

    assert stored_hash != "supersecret"


async def test_authenticate_returns_payload_on_correct_credentials(auth_service):
    user = User(email="user@example.com", password_hash="hash")
    user.id = uuid.uuid4()

    with (
        patch("src.services.auth.UserRepository") as repo,
        patch("src.services.auth.ph") as mock_ph,
    ):
        repo.return_value.get_by_email = AsyncMock(return_value=user)
        mock_ph.verify = MagicMock(return_value=True)

        result = await auth_service.authenticate(user.email, "password123")

    assert isinstance(result, UserPayload)
    assert result.id == str(user.id)


async def test_authenticate_raises_not_found_for_unknown_email(auth_service):
    with patch("src.services.auth.UserRepository") as repo:
        repo.return_value.get_by_email = AsyncMock(return_value=None)

        with pytest.raises(NotFoundError):
            await auth_service.authenticate("nobody@example.com", "pass")


async def test_authenticate_raises_wrong_password_on_mismatch(auth_service):
    user = User(email="user@example.com", password_hash="hash")

    with (
        patch("src.services.auth.UserRepository") as repo,
        patch("src.services.auth.ph") as mock_ph,
    ):
        repo.return_value.get_by_email = AsyncMock(return_value=user)
        mock_ph.verify = MagicMock(side_effect=VerifyMismatchError)

        with pytest.raises(WrongPasswordError):
            await auth_service.authenticate(user.email, "wrongpass")


async def test_issue_tokens_returns_both_tokens(auth_service):
    result = await auth_service.issue_tokens(str(uuid.uuid4()))

    assert isinstance(result, TokenResponse)
    assert result.access_token
    assert result.refresh_token
    assert result.token_type == "Bearer"


async def test_issue_tokens_access_and_refresh_are_distinct(auth_service):
    result = await auth_service.issue_tokens(str(uuid.uuid4()))

    assert result.access_token != result.refresh_token


async def test_issue_tokens_access_token_is_decodable(auth_service):
    user_id = str(uuid.uuid4())

    result = await auth_service.issue_tokens(user_id)

    assert decode_and_verify_token(result.access_token, "access") == user_id


async def test_verify_refresh_token_returns_user_id_for_valid_token(auth_service):
    user_id = str(uuid.uuid4())
    raw_token = auth_service._issue_token(
        user_id, "refresh", datetime.timedelta(days=7)
    )
    token_model = RefreshToken(
        user_id=uuid.uuid4(),
        token_hash=raw_token,
        expires_at=datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=7),
    )

    with patch("src.services.auth.RefreshTokenRepository") as repo:
        repo.return_value.get_active_by_hash = AsyncMock(return_value=token_model)

        result = await auth_service.verify_refresh_token(raw_token)

    assert result == user_id


async def test_verify_refresh_token_raises_when_not_found(auth_service):
    with patch("src.services.auth.RefreshTokenRepository") as repo:
        repo.return_value.get_active_by_hash = AsyncMock(return_value=None)

        with pytest.raises(TokenError, match="не существует"):
            await auth_service.verify_refresh_token("nonexistent")
