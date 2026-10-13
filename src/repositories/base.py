from abc import ABC
from typing import TypeVar
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from src.orm.models import Base

T = TypeVar("T", bound=Base)


class BaseRepository[T: Base](ABC):
    model: type[T]

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, entity_id: UUID) -> T | None:
        return await self._session.get(self.model, entity_id)

    async def add(self, entity: T) -> T:
        self._session.add(entity)
        await self._session.flush()
        return entity
