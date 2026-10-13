from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseSettings(BaseSettings):
    user: str = "admin"
    password: str = "admin"
    host: str = "localhost"
    port: int = 5432
    name: str = "dbname"

    @property
    def async_database_url(self) -> str:
        return f"postgresql+asyncpg://{self.user}:{self.password}@{self.host}:{self.port}/{self.name}"

    @property
    def database_url(self) -> str:
        return f"postgresql://{self.user}:{self.password}@{self.host}:{self.port}/{self.name}"

    model_config = SettingsConfigDict(
        env_prefix="database_",
        env_file=".env",
        extra="ignore",
    )


database_settings = DatabaseSettings()  # type: ignore[call-arg]
