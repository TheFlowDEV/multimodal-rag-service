from pydantic_settings import BaseSettings, SettingsConfigDict


class LLMSettings(BaseSettings):
    base_url: str = "http://localhost:11434/v1"
    api_key: str = "ollama"
    model: str = "gpt-4o-mini"
    temperature: float = 0.2
    max_tokens: int = 2048
    history_limit: int = 10
    retrieval_limit: int = 5
    max_context_images: int = 3

    model_config = SettingsConfigDict(
        env_prefix="llm_",
        env_file=".env",
        extra="ignore",
    )


llm_settings = LLMSettings()
