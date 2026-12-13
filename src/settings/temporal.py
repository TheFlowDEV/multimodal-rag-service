from pydantic_settings import BaseSettings, SettingsConfigDict


class TemporalSettings(BaseSettings):
    host: str = "localhost:7233"
    task_queue: str = "multimodal-rag-task-queue"
    heavy_task_queue: str = "multimodal-rag-document-ingestion-queue"
    model_config = SettingsConfigDict(
        env_prefix="temporal_",
        env_file=".env",
        extra="ignore",
    )


temporal_settings = TemporalSettings()
