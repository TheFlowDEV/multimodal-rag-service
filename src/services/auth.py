import datetime
import uuid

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

ph = PasswordHasher()


class AuthService:
    def __init__(self, uow: AsyncUnitOfWork) -> None:
        self._uow = uow

    def _issue_token(
        self, user_id: str, token_type: str, expires_delta: datetime.timedelta
    ):
        now = datetime.datetime.now(datetime.UTC)
        payload = {
            "sub": user_id,
            "iat": now,
            "exp": now + expires_delta,
            "type": token_type,
            "jti": str(uuid.uuid4()),
        }
        return jwt.encode(
            payload, auth_settings.secret_key, algorithm=auth_settings.algorithm
        )

    async def authenticate(self, email: str, password: str) -> UserPayload:
        async with self._uow as session:
            user_repo = UserRepository(session)
            user = await user_repo.get_by_email(email=email)
            if not user:
                raise NotFoundError("Пользователь с таким email не найден")
            try:
                ph.verify(user.password_hash, password)
            except VerifyMismatchError:
                raise WrongPasswordError("Неверный пароль")
            return UserPayload(id=str(user.id))

    async def create_user(self, email: str, password: str) -> UserPayload:
        async with self._uow as session:
            user_repo = UserRepository(session)
            if await user_repo.get_by_email(email):
                raise UserAlreadyRegistered(
                    "Пользователь уже зарегистрирован под данным email"
                )
            user = await user_repo.create(email=email, password_hash=ph.hash(password))
            return UserPayload(id=str(user.id))

    async def issue_tokens(self, user_id: str) -> TokenResponse:
        access_token = self._issue_token(
            user_id=user_id,
            token_type="access",
            expires_delta=datetime.timedelta(
                seconds=auth_settings.access_expire_seconds
            ),
        )
        refresh_token = self._issue_token(
            user_id=user_id,
            token_type="refresh",
            expires_delta=datetime.timedelta(
                seconds=auth_settings.refresh_expire_seconds
            ),
        )

        return TokenResponse(access_token=access_token, refresh_token=refresh_token)

    async def verify_refresh_token(self, refresh_token: str) -> str:
        async with self._uow as session:
            refresh_token_repo = RefreshTokenRepository(session)
            refresh_token_model = await refresh_token_repo.get_active_by_hash(
                token_hash=refresh_token
            )
            if not refresh_token_model:
                raise TokenError("Такого токена не существует")
            return decode_and_verify_token(refresh_token_model.token_hash, "refresh")
