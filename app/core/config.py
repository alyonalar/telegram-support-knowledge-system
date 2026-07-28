from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "sqlite:///./support.db"
    redis_url: str = "redis://localhost:6379/0"
    bot_token: str = ""
    openai_api_key: str = ""
    embedding_provider: str = "fake"
    default_confidence_threshold: float = 0.55
    admin_secret_token: str = Field(default="change-me")
    embedding_dimensions: int = 1536
    owner_telegram_id: int | None = None
    owner_api_token: str = ""
    backup_dir: str = "/backups"
    backup_daily_retention: int = 14
    backup_weekly_retention: int = 8
    backup_s3_bucket: str = ""
    backup_s3_prefix: str = "telegram-support"
    backup_s3_region: str = ""
    backup_s3_endpoint_url: str = ""
    backup_s3_access_key_id: str = ""
    backup_s3_secret_access_key: str = ""
    backup_s3_sse: str = "AES256"
    backup_s3_kms_key_id: str = ""
    review_negative_threshold: int = 3
    review_window_days: int = 7


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
