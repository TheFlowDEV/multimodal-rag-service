from pydantic_settings import BaseSettings, SettingsConfigDict


class MLServiceSettings(BaseSettings):
    url: str = "http://localhost:8001"
    timeout_seconds: float = 120.0

    model_config = SettingsConfigDict(
        env_prefix="ml_service_",
        env_file=".env",
        extra="ignore",
    )


ml_service_settings = MLServiceSettings()
