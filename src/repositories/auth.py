import datetime
from uuid import UUID

from sqlalchemy import select, update

from src.orm.models import RefreshToken, User
from src.repositories.base import BaseRepository


class UserRepository(BaseRepository[User]):
    model = User

    async def get_by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == email)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def create(self, email: str, password_hash: str) -> User:
        user = User(email=email, password_hash=password_hash)
        return await self.add(user)


class RefreshTokenRepository(BaseRepository[RefreshToken]):
    model = RefreshToken

    async def create(
        self,
        user_id: UUID,
        token_hash: str,
        expires_at: datetime.datetime,
    ) -> RefreshToken:
        token = RefreshToken(
            user_id=user_id,
            token_hash=token_hash,
            expires_at=expires_at,
        )
        return await self.add(token)

    async def get_active_by_hash(self, token_hash: str) -> RefreshToken | None:
        stmt = (
            select(RefreshToken)
            .where(
                RefreshToken.token_hash == token_hash, RefreshToken.revoked_at.is_(None)
            )
            .with_for_update()
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def revoke(self, token_hash: str) -> None:
        stmt = (
            update(RefreshToken)
            .where(
                RefreshToken.token_hash == token_hash, RefreshToken.revoked_at.is_(None)
            )
            .values(revoked_at=datetime.datetime.now(datetime.UTC))
        )
        await self._session.execute(stmt)
