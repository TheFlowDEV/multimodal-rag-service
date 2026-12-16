from pydantic_settings import BaseSettings, SettingsConfigDict


class QdrantSettings(BaseSettings):
    url: str = "http://localhost:6333"
    collection: str = "ingestion-collection"
    text_vector_size: int = 384
    image_vector_size: int = 512

    model_config = SettingsConfigDict(
        env_prefix="qdrant_",
        env_file=".env",
        extra="ignore",
    )


qdrant_settings = QdrantSettings()
