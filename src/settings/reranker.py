from pydantic_settings import BaseSettings, SettingsConfigDict


class RerankerSettings(BaseSettings):
    enabled: bool = False
    model: str = "jinaai/jina-reranker-v2-base-multilingual"
    candidates_limit: int = 20
    batch_size: int = 16

    model_config = SettingsConfigDict(
        env_prefix="reranker_",
        env_file=".env",
        extra="ignore",
    )


reranker_settings = RerankerSettings()
