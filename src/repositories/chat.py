from uuid import UUID

from sqlalchemy import select

from src.choices import ChatStatus
from src.orm.models import Chat
from src.repositories.base import BaseRepository


class ChatRepository(BaseRepository[Chat]):
    model = Chat

    async def get_user_chat(self, chat_id: UUID, user_id: UUID) -> Chat | None:
        stmt = select(Chat).where(
            Chat.id == chat_id,
            Chat.user_id == user_id,
            Chat.status == ChatStatus.ACTIVE,
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()
