from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select

from src.choices import MessageRole
from src.orm.models import Message
from src.repositories.base import BaseRepository


class MessageRepository(BaseRepository[Message]):
    model = Message

    async def create(
        self, *, chat_id: UUID, role: MessageRole, content: str
    ) -> Message:
        message = Message(chat_id=chat_id, role=role, content=content)
        return await self.add(message)

    async def list_by_chat(
        self, chat_id: UUID, limit: int | None = None
    ) -> Sequence[Message]:
        if limit is not None:
            stmt = (
                select(Message)
                .where(Message.chat_id == chat_id)
                .order_by(Message.created_at.desc())
                .limit(limit)
            )
            result = await self._session.execute(stmt)
            return list(reversed(result.scalars().all()))

        stmt = (
            select(Message)
            .where(Message.chat_id == chat_id)
            .order_by(Message.created_at.asc())
        )
        result = await self._session.execute(stmt)
        return result.scalars().all()
