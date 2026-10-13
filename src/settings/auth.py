from pydantic_settings import BaseSettings, SettingsConfigDict


class AuthSettings(BaseSettings):
    secret_key: str = "fake-secret"
    algorithm: str = "HS256"
    access_expire_seconds: int = 60
    refresh_expire_seconds: int = 3000

    model_config = SettingsConfigDict(
        env_prefix="auth_",
        env_file=".env",
        extra="ignore",
    )


auth_settings = AuthSettings()  # type: ignore[call-arg]
