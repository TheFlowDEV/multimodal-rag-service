import datetime
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from src.orm.models import RefreshToken, User
from src.repositories.auth import RefreshTokenRepository, UserRepository
from tests.repositories.conftest import compile_pg_sql


async def test_user_repo_get_by_id_delegates_to_session_get(
    mock_session: AsyncMock,
) -> None:
    user_id = uuid4()
    expected = User(email="a@example.com", password_hash="hash")
    mock_session.get.return_value = expected
    repo = UserRepository(mock_session)

    result = await repo.get_by_id(user_id)

    assert result is expected
    mock_session.get.assert_awaited_once_with(User, user_id)


async def test_user_repo_get_by_email_queries_by_email(
    mock_session: AsyncMock,
) -> None:
    expected = User(email="user@example.com", password_hash="hash")
    exec_result = MagicMock()
    exec_result.scalar_one_or_none.return_value = expected
    mock_session.execute.return_value = exec_result
    repo = UserRepository(mock_session)

    result = await repo.get_by_email("user@example.com")

    assert result is expected
    sql = compile_pg_sql(mock_session.execute.await_args.args[0])
    assert "FROM users" in sql
    assert "users.email = 'user@example.com'" in sql


async def test_user_repo_create_adds_and_flushes(mock_session: AsyncMock) -> None:
    repo = UserRepository(mock_session)

    user = await repo.create(email="new@example.com", password_hash="hashed")

    assert isinstance(user, User)
    assert user.email == "new@example.com"
    assert user.password_hash == "hashed"
    mock_session.add.assert_called_once_with(user)
    mock_session.flush.assert_awaited_once()


async def test_refresh_token_repo_create_adds_and_flushes(
    mock_session: AsyncMock,
) -> None:
    user_id = uuid4()
    expires_at = datetime.datetime.now(datetime.UTC) + datetime.timedelta(hours=1)
    repo = RefreshTokenRepository(mock_session)

    token = await repo.create(
        user_id=user_id,
        token_hash="abc123",
        expires_at=expires_at,
    )

    assert isinstance(token, RefreshToken)
    assert token.user_id == user_id
    assert token.token_hash == "abc123"
    assert token.expires_at == expires_at
    mock_session.add.assert_called_once_with(token)
    mock_session.flush.assert_awaited_once()


async def test_refresh_token_repo_get_active_by_hash_uses_for_update(
    mock_session: AsyncMock,
) -> None:
    expected = RefreshToken(
        user_id=uuid4(),
        token_hash="deadbeef",
        expires_at=datetime.datetime.now(datetime.UTC),
    )
    exec_result = MagicMock()
    exec_result.scalar_one_or_none.return_value = expected
    mock_session.execute.return_value = exec_result
    repo = RefreshTokenRepository(mock_session)

    result = await repo.get_active_by_hash("deadbeef")

    assert result is expected
    sql = compile_pg_sql(mock_session.execute.await_args.args[0])
    assert "refresh_tokens.token_hash = 'deadbeef'" in sql
    assert "refresh_tokens.revoked_at IS NULL" in sql
    assert "FOR UPDATE" in sql


async def test_refresh_token_repo_revoke_updates_active_token(
    mock_session: AsyncMock,
) -> None:
    repo = RefreshTokenRepository(mock_session)

    await repo.revoke("deadbeef")

    mock_session.execute.assert_awaited_once()
    sql = compile_pg_sql(mock_session.execute.await_args.args[0])
    assert "UPDATE refresh_tokens SET revoked_at=" in sql
    assert "refresh_tokens.token_hash = 'deadbeef'" in sql
    assert "refresh_tokens.revoked_at IS NULL" in sql
