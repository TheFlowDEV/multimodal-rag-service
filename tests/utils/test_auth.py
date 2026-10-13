import datetime
import uuid

import jwt
import pytest

from src.exceptions import TokenError
from src.settings.auth import auth_settings
from src.utils.auth import decode_and_verify_token

_SECRET = auth_settings.secret_key
_ALGO = auth_settings.algorithm


def _token(
    *,
    user_id: str | None = None,
    token_type: str = "access",
    exp_delta: datetime.timedelta = datetime.timedelta(minutes=15),
) -> str:
    uid = user_id or str(uuid.uuid4())
    now = datetime.datetime.now(datetime.UTC)
    return jwt.encode(
        {"sub": uid, "iat": now, "exp": now + exp_delta, "type": token_type},
        _SECRET,
        algorithm=_ALGO,
    )


def test_decode_returns_user_id_for_valid_access_token():
    user_id = str(uuid.uuid4())
    result = decode_and_verify_token(
        _token(user_id=user_id, token_type="access"), "access"
    )
    assert result == user_id


def test_decode_returns_user_id_for_valid_refresh_token():
    user_id = str(uuid.uuid4())
    result = decode_and_verify_token(
        _token(user_id=user_id, token_type="refresh"), "refresh"
    )
    assert result == user_id


def test_decode_raises_when_token_expired():
    with pytest.raises(TokenError, match="истёк"):
        decode_and_verify_token(
            _token(exp_delta=datetime.timedelta(seconds=-1)), "access"
        )


def test_decode_raises_for_garbage_string():
    with pytest.raises(TokenError, match="Невалидный"):
        decode_and_verify_token("not.a.jwt", "access")


def test_decode_raises_for_wrong_secret():
    tok = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "exp": datetime.datetime.now(datetime.UTC) + datetime.timedelta(minutes=5),
            "type": "access",
        },
        key="wrong-secret",
        algorithm=_ALGO,
    )
    with pytest.raises(TokenError, match="Невалидный"):
        decode_and_verify_token(tok, "access")


def test_decode_raises_on_token_type_mismatch():
    with pytest.raises(TokenError, match="Неверный тип токена"):
        decode_and_verify_token(_token(token_type="refresh"), "access")


def test_decode_raises_when_type_claim_missing():
    tok = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "exp": datetime.datetime.now(datetime.UTC) + datetime.timedelta(minutes=5),
        },
        _SECRET,
        algorithm=_ALGO,
    )
    with pytest.raises(TokenError, match="Неверный тип токена"):
        decode_and_verify_token(tok, "access")


def test_decode_raises_when_sub_missing():
    tok = jwt.encode(
        {
            "exp": datetime.datetime.now(datetime.UTC) + datetime.timedelta(minutes=5),
            "type": "access",
        },
        _SECRET,
        algorithm=_ALGO,
    )
    with pytest.raises(TokenError, match="sub"):
        decode_and_verify_token(tok, "access")
