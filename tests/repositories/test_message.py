from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from src.choices import MessageRole
from src.orm.models import Message
from src.repositories.message import MessageRepository
from tests.repositories.conftest import compile_pg_sql


async def test_message_repo_create_adds_and_flushes(mock_session: AsyncMock) -> None:
    chat_id = uuid4()
    repo = MessageRepository(mock_session)

    msg = await repo.create(chat_id=chat_id, role=MessageRole.USER, content="Привет")

    assert isinstance(msg, Message)
    assert msg.chat_id == chat_id
    assert msg.role == MessageRole.USER
    assert msg.content == "Привет"
    mock_session.add.assert_called_once_with(msg)
    mock_session.flush.assert_awaited_once()


async def test_message_repo_list_by_chat_without_limit_orders_asc(
    mock_session: AsyncMock,
) -> None:
    chat_id = uuid4()
    m1 = Message(chat_id=chat_id, role=MessageRole.USER, content="first")
    m2 = Message(chat_id=chat_id, role=MessageRole.ASSISTANT, content="second")
    exec_result = MagicMock()
    exec_result.scalars.return_value.all.return_value = [m1, m2]
    mock_session.execute.return_value = exec_result
    repo = MessageRepository(mock_session)

    result = await repo.list_by_chat(chat_id)

    assert list(result) == [m1, m2]
    sql = compile_pg_sql(mock_session.execute.await_args.args[0])
    assert "ORDER BY messages.created_at ASC" in sql
    assert "LIMIT" not in sql


async def test_message_repo_list_by_chat_with_limit_returns_latest_in_chronological_order(
    mock_session: AsyncMock,
) -> None:
    chat_id = uuid4()
    latest = Message(chat_id=chat_id, role=MessageRole.ASSISTANT, content="latest")
    earlier = Message(chat_id=chat_id, role=MessageRole.USER, content="earlier")
    exec_result = MagicMock()
    exec_result.scalars.return_value.all.return_value = [latest, earlier]
    mock_session.execute.return_value = exec_result
    repo = MessageRepository(mock_session)

    result = await repo.list_by_chat(chat_id, limit=2)

    assert list(result) == [earlier, latest]
    sql = compile_pg_sql(mock_session.execute.await_args.args[0])
    assert "ORDER BY messages.created_at DESC" in sql
    assert "LIMIT 2" in sql
