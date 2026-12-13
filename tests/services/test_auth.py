import datetime
import uuid
from hashlib import sha256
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


async def test_issue_tokens_returns_both_tokens_and_persists_hash(auth_service):
    user_id = str(uuid.uuid4())

    with patch("src.services.auth.RefreshTokenRepository") as repo:
        repo.return_value.create = AsyncMock()

        result = await auth_service.issue_tokens(user_id)

    assert isinstance(result, TokenResponse)
    assert result.access_token
    assert result.refresh_token
    assert result.token_type == "Bearer"
    repo.return_value.create.assert_awaited_once()
    stored_user_id, stored_hash, stored_expires_at = (
        repo.return_value.create.call_args.args
    )
    assert stored_user_id == uuid.UUID(user_id)
    assert stored_hash == sha256(result.refresh_token.encode()).hexdigest()
    assert isinstance(stored_expires_at, datetime.datetime)


async def test_issue_tokens_access_and_refresh_are_distinct(auth_service):
    with patch("src.services.auth.RefreshTokenRepository") as repo:
        repo.return_value.create = AsyncMock()

        result = await auth_service.issue_tokens(str(uuid.uuid4()))

    assert result.access_token != result.refresh_token


async def test_issue_tokens_access_token_is_decodable(auth_service):
    user_id = str(uuid.uuid4())

    with patch("src.services.auth.RefreshTokenRepository") as repo:
        repo.return_value.create = AsyncMock()

        result = await auth_service.issue_tokens(user_id)

    assert decode_and_verify_token(result.access_token, "access") == user_id


async def test_refresh_tokens_rotates_and_returns_new_pair(auth_service):
    user_id = str(uuid.uuid4())
    now = datetime.datetime.now(datetime.UTC)
    raw_token = auth_service._issue_token(
        user_id, "refresh", datetime.timedelta(days=7), now
    )
    token_hash = sha256(raw_token.encode()).hexdigest()
    token_model = RefreshToken(
        user_id=uuid.UUID(user_id),
        token_hash=token_hash,
        expires_at=now + datetime.timedelta(days=7),
    )

    with patch("src.services.auth.RefreshTokenRepository") as repo:
        repo.return_value.get_active_by_hash = AsyncMock(return_value=token_model)
        repo.return_value.revoke = AsyncMock()
        repo.return_value.create = AsyncMock()

        result = await auth_service.refresh_tokens(raw_token)

    assert isinstance(result, TokenResponse)
    assert result.refresh_token != raw_token
    assert decode_and_verify_token(result.access_token, "access") == user_id
    repo.return_value.get_active_by_hash.assert_awaited_once_with(token_hash)
    repo.return_value.revoke.assert_awaited_once_with(token_hash)
    repo.return_value.create.assert_awaited_once()
    new_stored_hash = repo.return_value.create.call_args.args[1]
    assert new_stored_hash == sha256(result.refresh_token.encode()).hexdigest()


async def test_refresh_tokens_raises_when_not_found(auth_service):
    user_id = str(uuid.uuid4())
    raw_token = auth_service._issue_token(
        user_id,
        "refresh",
        datetime.timedelta(days=7),
        datetime.datetime.now(datetime.UTC),
    )

    with patch("src.services.auth.RefreshTokenRepository") as repo:
        repo.return_value.get_active_by_hash = AsyncMock(return_value=None)
        repo.return_value.revoke = AsyncMock()
        repo.return_value.create = AsyncMock()

        with pytest.raises(TokenError, match="не существует"):
            await auth_service.refresh_tokens(raw_token)

    repo.return_value.revoke.assert_not_awaited()
    repo.return_value.create.assert_not_awaited()


async def test_refresh_tokens_raises_for_invalid_jwt_without_db_call(
    auth_service, mock_uow
):
    with pytest.raises(TokenError, match="Невалидный"):
        await auth_service.refresh_tokens("not-a-valid-jwt")

    mock_uow.__aenter__.assert_not_awaited()


async def test_logout_revokes_token_hash(auth_service):
    user_id = str(uuid.uuid4())
    raw_token = auth_service._issue_token(
        user_id,
        "refresh",
        datetime.timedelta(days=7),
        datetime.datetime.now(datetime.UTC),
    )
    expected_hash = sha256(raw_token.encode()).hexdigest()

    with patch("src.services.auth.RefreshTokenRepository") as repo:
        repo.return_value.revoke = AsyncMock()

        await auth_service.logout(raw_token)

    repo.return_value.revoke.assert_awaited_once_with(expected_hash)


async def test_logout_raises_for_invalid_token_without_db_call(auth_service, mock_uow):
    with pytest.raises(TokenError, match="Невалидный"):
        await auth_service.logout("bogus-token")

    mock_uow.__aenter__.assert_not_awaited()
