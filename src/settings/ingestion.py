from pydantic_settings import BaseSettings, SettingsConfigDict


class IngestionSettings(BaseSettings):
    chunk_size: int = 800
    chunk_overlap: int = 150
    text_batch_size: int = 32
    image_batch_size: int = 16
    max_file_size_bytes: int = 50 * 1024 * 1024

    model_config = SettingsConfigDict(
        env_prefix="ingestion_",
        env_file=".env",
        extra="ignore",
    )


ingestion_settings = IngestionSettings()
