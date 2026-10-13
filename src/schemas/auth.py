from typing import Annotated

import msgspec

EmailStr = Annotated[
    str, msgspec.Meta(pattern=r"^[\w\.-]+@[\w\.-]+\.\w+$", description="User Email")
]
PasswordStr = Annotated[
    str, msgspec.Meta(min_length=8, max_length=64, description="User Password")
]


class AuthPayload(msgspec.Struct):
    email: EmailStr
    password: PasswordStr


class RefreshPayload(msgspec.Struct):
    refresh_token: str


class TokenResponse(msgspec.Struct):
    access_token: str
    refresh_token: str
    token_type: str = "Bearer"


class UserPayload(msgspec.Struct):
    id: str
