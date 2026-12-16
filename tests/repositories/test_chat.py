from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from src.choices import ChatStatus
from src.orm.models import Chat
from src.repositories.chat import ChatRepository
from tests.repositories.conftest import compile_pg_sql


async def test_chat_repo_create_sets_active_status_and_flushes(
    mock_session: AsyncMock,
) -> None:
    user_id = uuid4()
    repo = ChatRepository(mock_session)

    chat = await repo.create(user_id=user_id, title="Лекции")

    assert isinstance(chat, Chat)
    assert chat.user_id == user_id
    assert chat.title == "Лекции"
    assert chat.status == ChatStatus.ACTIVE
    mock_session.add.assert_called_once_with(chat)
    mock_session.flush.assert_awaited_once()


async def test_chat_repo_get_user_chat_filters_by_owner_and_active(
    mock_session: AsyncMock,
) -> None:
    chat_id = uuid4()
    user_id = uuid4()
    expected = Chat(user_id=user_id, title="Блокнот", status=ChatStatus.ACTIVE)
    exec_result = MagicMock()
    exec_result.scalar_one_or_none.return_value = expected
    mock_session.execute.return_value = exec_result
    repo = ChatRepository(mock_session)

    result = await repo.get_user_chat(chat_id=chat_id, user_id=user_id)

    assert result is expected
    sql = compile_pg_sql(mock_session.execute.await_args.args[0])
    assert "FROM chats" in sql
    assert "chats.user_id =" in sql
    assert "chats.status = 'ACTIVE'" in sql


async def test_chat_repo_list_by_user_returns_active_ordered_desc(
    mock_session: AsyncMock,
) -> None:
    user_id = uuid4()
    chats = [Chat(user_id=user_id, title="A"), Chat(user_id=user_id, title="B")]
    exec_result = MagicMock()
    exec_result.scalars.return_value.all.return_value = chats
    mock_session.execute.return_value = exec_result
    repo = ChatRepository(mock_session)

    result = await repo.list_by_user(user_id)

    assert list(result) == chats
    sql = compile_pg_sql(mock_session.execute.await_args.args[0])
    assert "chats.status = 'ACTIVE'" in sql
    assert "ORDER BY chats.created_at DESC" in sql


async def test_chat_repo_update_title_executes_update(mock_session: AsyncMock) -> None:
    chat_id = uuid4()
    repo = ChatRepository(mock_session)

    await repo.update_title(chat_id=chat_id, title="Новое имя")

    mock_session.execute.assert_awaited_once()
    sql = compile_pg_sql(mock_session.execute.await_args.args[0])
    assert "UPDATE chats SET title='Новое имя'" in sql


async def test_chat_repo_update_status_executes_update(mock_session: AsyncMock) -> None:
    chat_id = uuid4()
    repo = ChatRepository(mock_session)

    await repo.update_status(chat_id=chat_id, status=ChatStatus.DELETING)

    mock_session.execute.assert_awaited_once()
    sql = compile_pg_sql(mock_session.execute.await_args.args[0])
    assert "UPDATE chats SET status='DELETING'" in sql


async def test_chat_repo_delete_by_id_executes_delete(mock_session: AsyncMock) -> None:
    chat_id = uuid4()
    repo = ChatRepository(mock_session)

    await repo.delete_by_id(chat_id)

    mock_session.execute.assert_awaited_once()
    sql = compile_pg_sql(mock_session.execute.await_args.args[0])
    assert "DELETE FROM chats WHERE chats.id =" in sql
