import asyncio
import datetime
import uuid
from hashlib import sha256

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from src.exceptions import (
    NotFoundError,
    TokenError,
    UserAlreadyRegistered,
    WrongPasswordError,
)
from src.orm.unit_of_work import AsyncUnitOfWork
from src.repositories.auth import RefreshTokenRepository, UserRepository
from src.schemas.auth import TokenResponse, UserPayload
from src.settings.auth import auth_settings
from src.utils.auth import decode_and_verify_token

ph = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)


class AuthService:
    def __init__(self, uow: AsyncUnitOfWork) -> None:
        self._uow = uow

    def _issue_token(
        self,
        user_id: str,
        token_type: str,
        expires_delta: datetime.timedelta,
        issued_at: datetime.datetime,
    ):
        payload = {
            "sub": user_id,
            "iat": issued_at,
            "exp": issued_at + expires_delta,
            "type": token_type,
            "jti": str(uuid.uuid4()),
        }
        return jwt.encode(
            payload, auth_settings.secret_key, algorithm=auth_settings.algorithm
        )

    async def _issue_and_store_tokens(
        self, repo: RefreshTokenRepository, user_id: str
    ) -> TokenResponse:
        now = datetime.datetime.now(datetime.UTC)
        access_token = self._issue_token(
            user_id=user_id,
            token_type="access",
            expires_delta=datetime.timedelta(
                seconds=auth_settings.access_expire_seconds
            ),
            issued_at=now,
        )
        refresh_token = self._issue_token(
            user_id=user_id,
            token_type="refresh",
            expires_delta=datetime.timedelta(
                seconds=auth_settings.refresh_expire_seconds
            ),
            issued_at=now,
        )
        await repo.create(
            uuid.UUID(user_id),
            sha256(refresh_token.encode()).hexdigest(),
            now + datetime.timedelta(seconds=auth_settings.refresh_expire_seconds),
        )
        return TokenResponse(access_token=access_token, refresh_token=refresh_token)

    async def issue_tokens(self, user_id: str) -> TokenResponse:
        async with self._uow as session:
            return await self._issue_and_store_tokens(
                RefreshTokenRepository(session), user_id
            )

    async def refresh_tokens(self, refresh_token: str) -> TokenResponse:
        user_id = decode_and_verify_token(refresh_token, "refresh")
        token_hash = sha256(refresh_token.encode()).hexdigest()

        async with self._uow as session:
            repo = RefreshTokenRepository(session)
            if not await repo.get_active_by_hash(token_hash):
                raise TokenError("Такого токена не существует")
            await repo.revoke(token_hash)
            return await self._issue_and_store_tokens(repo, user_id)

    async def logout(self, refresh_token: str) -> None:
        decode_and_verify_token(refresh_token, "refresh")
        token_hash = sha256(refresh_token.encode()).hexdigest()

        async with self._uow as session:
            repo = RefreshTokenRepository(session)
            await repo.revoke(token_hash)

    async def authenticate(self, email: str, password: str) -> UserPayload:
        async with self._uow as session:
            user_repo = UserRepository(session)
            user = await user_repo.get_by_email(email=email)
        if not user:
            raise NotFoundError("Пользователь с таким email не найден")
        try:
            await asyncio.to_thread(ph.verify, user.password_hash, password)
        except VerifyMismatchError:
            raise WrongPasswordError("Неверный пароль")
        return UserPayload(id=str(user.id))

    async def create_user(self, email: str, password: str) -> UserPayload:
        password_hash = await asyncio.to_thread(ph.hash, password)
        async with self._uow as session:
            user_repo = UserRepository(session)
            if await user_repo.get_by_email(email):
                raise UserAlreadyRegistered(
                    "Пользователь уже зарегистрирован под данным email"
                )
            user = await user_repo.create(email=email, password_hash=password_hash)
            return UserPayload(id=str(user.id))
