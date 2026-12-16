from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import delete, select, update

from src.choices import ChatStatus
from src.orm.models import Chat
from src.repositories.base import BaseRepository


class ChatRepository(BaseRepository[Chat]):
    model = Chat

    async def create(self, *, user_id: UUID, title: str) -> Chat:
        chat = Chat(user_id=user_id, title=title, status=ChatStatus.ACTIVE)
        return await self.add(chat)

    async def get_user_chat(self, chat_id: UUID, user_id: UUID) -> Chat | None:
        stmt = select(Chat).where(
            Chat.id == chat_id,
            Chat.user_id == user_id,
            Chat.status == ChatStatus.ACTIVE,
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_user(self, user_id: UUID) -> Sequence[Chat]:
        stmt = (
            select(Chat)
            .where(Chat.user_id == user_id, Chat.status == ChatStatus.ACTIVE)
            .order_by(Chat.created_at.desc())
        )
        result = await self._session.execute(stmt)
        return result.scalars().all()

    async def update_title(self, chat_id: UUID, title: str) -> None:
        stmt = update(Chat).where(Chat.id == chat_id).values(title=title)
        await self._session.execute(stmt)

    async def update_status(self, chat_id: UUID, status: ChatStatus) -> None:
        stmt = update(Chat).where(Chat.id == chat_id).values(status=status)
        await self._session.execute(stmt)

    async def delete_by_id(self, chat_id: UUID) -> None:
        stmt = delete(Chat).where(Chat.id == chat_id)
        await self._session.execute(stmt)
