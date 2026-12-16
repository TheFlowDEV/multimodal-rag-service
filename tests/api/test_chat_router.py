import datetime
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest
from litestar.di import Provide
from litestar.middleware import DefineMiddleware
from litestar.response import ServerSentEventMessage
from litestar.status_codes import (
    HTTP_200_OK,
    HTTP_201_CREATED,
    HTTP_202_ACCEPTED,
    HTTP_404_NOT_FOUND,
)
from litestar.testing import create_test_client

from src.api.app import app_error_handler
from src.api.routers import ChatController
from src.choices import ChatStatus, MessageRole
from src.exceptions import AppError, NotFoundError
from src.schemas.chat import ChatResponse, MessageResponse
from src.services.chat import ChatService
from tests.api.conftest import TEST_USER_ID, FakeAuthMiddleware


@pytest.fixture
def mock_chat_service() -> AsyncMock:
    return AsyncMock(spec=ChatService)


@pytest.fixture
def client(mock_chat_service: AsyncMock, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        ChatController,
        "dependencies",
        {"chat_service": Provide(lambda: mock_chat_service, sync_to_thread=False)},
    )
    with create_test_client(
        route_handlers=[ChatController],
        middleware=[DefineMiddleware(FakeAuthMiddleware)],
        exception_handlers={AppError: app_error_handler},
    ) as test_client:
        yield test_client


def _chat_response(
    chat_id: UUID | None = None, title: str = "Новый блокнот"
) -> ChatResponse:
    return ChatResponse(
        id=chat_id or uuid4(),
        title=title,
        status=ChatStatus.ACTIVE,
        created_at=datetime.datetime.now(datetime.UTC),
    )


def test_create_chat_returns_201(client, mock_chat_service: AsyncMock) -> None:
    chat = _chat_response(title="Лекции ML")
    mock_chat_service.create_chat.return_value = chat

    response = client.post("/api/v1/chats", json={"title": "Лекции ML"})

    assert response.status_code == HTTP_201_CREATED
    assert response.json()["id"] == str(chat.id)
    assert response.json()["title"] == "Лекции ML"
    mock_chat_service.create_chat.assert_awaited_once_with(
        user_id=TEST_USER_ID, title="Лекции ML"
    )


def test_list_chats_returns_200(client, mock_chat_service: AsyncMock) -> None:
    chats = [_chat_response(title="Чат 1"), _chat_response(title="Чат 2")]
    mock_chat_service.list_chats.return_value = chats

    response = client.get("/api/v1/chats")

    assert response.status_code == HTTP_200_OK
    assert len(response.json()) == 2
    mock_chat_service.list_chats.assert_awaited_once_with(user_id=TEST_USER_ID)


def test_get_chat_returns_200(client, mock_chat_service: AsyncMock) -> None:
    chat = _chat_response(title="Диплом")
    mock_chat_service.get_chat.return_value = chat

    response = client.get(f"/api/v1/chats/{chat.id}")

    assert response.status_code == HTTP_200_OK
    assert response.json()["id"] == str(chat.id)
    mock_chat_service.get_chat.assert_awaited_once_with(
        user_id=TEST_USER_ID, chat_id=chat.id
    )


def test_update_chat_returns_updated_title(
    client, mock_chat_service: AsyncMock
) -> None:
    chat_id = uuid4()
    updated = _chat_response(chat_id=chat_id, title="Новое")
    mock_chat_service.update_chat.return_value = updated

    response = client.patch(f"/api/v1/chats/{chat_id}", json={"title": "Новое"})

    assert response.status_code == HTTP_200_OK
    assert response.json()["title"] == "Новое"
    mock_chat_service.update_chat.assert_awaited_once_with(
        user_id=TEST_USER_ID, chat_id=chat_id, title="Новое"
    )


def test_delete_chat_returns_202(client, mock_chat_service: AsyncMock) -> None:
    chat_id = uuid4()

    response = client.delete(f"/api/v1/chats/{chat_id}")

    assert response.status_code == HTTP_202_ACCEPTED
    mock_chat_service.delete_chat.assert_awaited_once_with(
        user_id=TEST_USER_ID, chat_id=chat_id
    )


def test_list_messages_returns_history(client, mock_chat_service: AsyncMock) -> None:
    chat_id = uuid4()
    msg = MessageResponse(
        id=uuid4(),
        chat_id=chat_id,
        role=MessageRole.USER,
        content="Привет",
        created_at=datetime.datetime.now(datetime.UTC),
    )
    mock_chat_service.list_messages.return_value = [msg]

    response = client.get(f"/api/v1/chats/{chat_id}/messages")

    assert response.status_code == HTTP_200_OK
    assert response.json()[0]["content"] == "Привет"
    mock_chat_service.list_messages.assert_awaited_once_with(
        user_id=TEST_USER_ID, chat_id=chat_id
    )


def test_send_message_streams_sse_events(client, mock_chat_service: AsyncMock) -> None:
    chat_id = uuid4()

    async def _stream():
        yield ServerSentEventMessage(event="sources", data="[]")
        yield ServerSentEventMessage(event="delta", data='{"text": "Привет!"}')
        yield ServerSentEventMessage(event="done", data='{"message_id": "1"}')

    mock_chat_service.prepare_answer_stream.return_value = _stream()

    response = client.post(
        f"/api/v1/chats/{chat_id}/messages",
        json={"content": "Привет", "use_reranker": True},
    )

    assert response.status_code == HTTP_200_OK
    assert "text/event-stream" in response.headers["content-type"]
    assert "event: sources" in response.text
    assert 'data: {"text": "Привет!"}' in response.text
    assert "event: done" in response.text
    mock_chat_service.prepare_answer_stream.assert_awaited_once_with(
        user_id=TEST_USER_ID,
        chat_id=chat_id,
        content="Привет",
        use_reranker=True,
    )


def test_send_message_returns_404_when_chat_missing(
    client, mock_chat_service: AsyncMock
) -> None:
    chat_id = uuid4()
    mock_chat_service.prepare_answer_stream.side_effect = NotFoundError("Чат не найден")

    response = client.post(
        f"/api/v1/chats/{chat_id}/messages",
        json={"content": "Привет"},
    )

    assert response.status_code == HTTP_404_NOT_FOUND
    assert response.json()["detail"] == "Чат не найден"
