from pydantic_settings import BaseSettings, SettingsConfigDict


class TemporalSettings(BaseSettings):
    host: str = "localhost:7233"
    task_queue: str = "document-ingestion-queue"

    model_config = SettingsConfigDict(
        env_prefix="temporal_",
        env_file=".env",
        extra="ignore",
    )


temporal_settings = TemporalSettings()
