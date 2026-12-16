from pydantic_settings import BaseSettings, SettingsConfigDict


class EmbeddingsSettings(BaseSettings):
    text_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    clip_text_model: str = "Qdrant/clip-ViT-B-32-text"
    clip_image_model: str = "Qdrant/clip-ViT-B-32-vision"

    model_config = SettingsConfigDict(
        env_prefix="embeddings_",
        env_file=".env",
        extra="ignore",
    )


embeddings_settings = EmbeddingsSettings()
