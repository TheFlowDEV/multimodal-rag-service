import jwt

from src.exceptions import TokenError
from src.settings.auth import auth_settings


def decode_and_verify_token(token: str, expected_type: str) -> str:
    """Декодирует токен, проверяет срок годности и тип. Возвращает user_id."""
    try:
        payload = jwt.decode(
            token, auth_settings.secret_key, algorithms=[auth_settings.algorithm]
        )
    except jwt.ExpiredSignatureError:
        raise TokenError("Токен истёк")
    except jwt.InvalidTokenError:
        raise TokenError("Невалидный токен")

    token_type = payload.get("type")
    if token_type != expected_type:
        raise TokenError(
            f"Неверный тип токена: ожидался {expected_type}, получен {token_type}"
        )

    user_id = payload.get("sub")
    if not user_id:
        raise TokenError("В токене отсутствует идентификатор пользователя (sub)")

    return str(user_id)
