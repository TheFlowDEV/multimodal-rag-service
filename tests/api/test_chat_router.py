import datetime
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest
from litestar.connection import ASGIConnection
from litestar.di import Provide
from litestar.middleware import DefineMiddleware
from litestar.middleware.authentication import (
    AbstractAuthenticationMiddleware,
    AuthenticationResult,
)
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

TEST_USER_ID = uuid4()


class _FakeAuthMiddleware(AbstractAuthenticationMiddleware):
    async def authenticate_request(
        self, connection: ASGIConnection
    ) -> AuthenticationResult:
        return AuthenticationResult(user=str(TEST_USER_ID), auth=None)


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
        middleware=[DefineMiddleware(_FakeAuthMiddleware)],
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


def test_list_and_get_and_update_and_delete_chat(
    client, mock_chat_service: AsyncMock
) -> None:
    chat = _chat_response(title="Старое")
    updated = _chat_response(chat_id=chat.id, title="Новое")
    mock_chat_service.list_chats.return_value = [chat]
    mock_chat_service.get_chat.return_value = chat
    mock_chat_service.update_chat.return_value = updated

    assert client.get("/api/v1/chats").status_code == HTTP_200_OK
    assert client.get(f"/api/v1/chats/{chat.id}").status_code == HTTP_200_OK

    patch_resp = client.patch(f"/api/v1/chats/{chat.id}", json={"title": "Новое"})
    assert patch_resp.status_code == HTTP_200_OK
    assert patch_resp.json()["title"] == "Новое"

    del_resp = client.delete(f"/api/v1/chats/{chat.id}")
    assert del_resp.status_code == HTTP_202_ACCEPTED
    mock_chat_service.delete_chat.assert_awaited_once_with(
        user_id=TEST_USER_ID, chat_id=chat.id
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
