from pydantic_settings import BaseSettings, SettingsConfigDict


class S3Settings(BaseSettings):
    url: str = "http://localhost:9000"
    bucket: str = "ingestion-files"
    access_key_id: str = "minioadmin"
    secret_access_key: str = "minioadmin"

    model_config = SettingsConfigDict(
        env_prefix="s3_",
        env_file=".env",
        extra="ignore",
    )


s3_settings = S3Settings()
