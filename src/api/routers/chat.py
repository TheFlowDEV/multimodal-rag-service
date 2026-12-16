from typing import Any
from uuid import UUID

from litestar import Controller, Request, delete, get, patch, post
from litestar.di import Provide
from litestar.response import ServerSentEvent
from litestar.status_codes import HTTP_200_OK, HTTP_201_CREATED, HTTP_202_ACCEPTED
from litestar.types import Dependencies

from src.api.dependencies.services import provide_chat_service
from src.schemas.chat import (
    ChatResponse,
    CreateChatPayload,
    MessageResponse,
    SendMessagePayload,
    UpdateChatPayload,
)
from src.services.chat import ChatService


class ChatController(Controller):
    path = "/api/v1/chats"

    dependencies: Dependencies = {
        "chat_service": Provide(provide_chat_service),
    }

    @post("/", status_code=HTTP_201_CREATED)
    async def create_chat(
        self,
        data: CreateChatPayload,
        request: Request[str, Any, Any],
        chat_service: ChatService,
    ) -> ChatResponse:
        """Создаёт новый чат (блокнот)."""
        return await chat_service.create_chat(
            user_id=UUID(request.user),
            title=data.title,
        )

    @get("/")
    async def list_chats(
        self,
        request: Request[str, Any, Any],
        chat_service: ChatService,
    ) -> list[ChatResponse]:
        """Возвращает активные чаты текущего пользователя."""
        return await chat_service.list_chats(user_id=UUID(request.user))

    @get("/{chat_id:uuid}")
    async def get_chat(
        self,
        chat_id: UUID,
        request: Request[str, Any, Any],
        chat_service: ChatService,
    ) -> ChatResponse:
        """Возвращает данные конкретного чата."""
        return await chat_service.get_chat(
            user_id=UUID(request.user),
            chat_id=chat_id,
        )

    @patch("/{chat_id:uuid}")
    async def update_chat(
        self,
        chat_id: UUID,
        data: UpdateChatPayload,
        request: Request[str, Any, Any],
        chat_service: ChatService,
    ) -> ChatResponse:
        """Переименовывает чат."""
        return await chat_service.update_chat(
            user_id=UUID(request.user),
            chat_id=chat_id,
            title=data.title,
        )

    @delete("/{chat_id:uuid}", status_code=HTTP_202_ACCEPTED)
    async def delete_chat(
        self,
        chat_id: UUID,
        request: Request[str, Any, Any],
        chat_service: ChatService,
    ) -> None:
        """Помечает чат на удаление и запускает асинхронную очистку в Temporal."""
        await chat_service.delete_chat(
            user_id=UUID(request.user),
            chat_id=chat_id,
        )

    @get("/{chat_id:uuid}/messages")
    async def list_messages(
        self,
        chat_id: UUID,
        request: Request[str, Any, Any],
        chat_service: ChatService,
    ) -> list[MessageResponse]:
        """Возвращает историю сообщений чата."""
        return await chat_service.list_messages(
            user_id=UUID(request.user),
            chat_id=chat_id,
        )

    @post("/{chat_id:uuid}/messages", status_code=HTTP_200_OK)
    async def send_message(
        self,
        chat_id: UUID,
        data: SendMessagePayload,
        request: Request[str, Any, Any],
        chat_service: ChatService,
    ) -> ServerSentEvent:
        """Выполняет мультимодальный RAG и стримит ответ через SSE."""
        stream = await chat_service.prepare_answer_stream(
            user_id=UUID(request.user),
            chat_id=chat_id,
            content=data.content,
            use_reranker=data.use_reranker,
        )
        return ServerSentEvent(stream)
