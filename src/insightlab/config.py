from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="INSIGHTLAB_",
        extra="ignore",
    )

    app_name: str = "InsightLab"
    environment: Literal["local", "staging", "production"] = "local"
    debug: bool = False
    database_url: str
    genderize_api_key: str = Field(min_length=1, repr=False)
    upstream_timeout_seconds: float = Field(default=10.0, gt=0)

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        if not value.startswith("postgresql+asyncpg://"):
            raise ValueError("INSIGHTLAB_DATABASE_URL must use postgresql+asyncpg")
        return value
