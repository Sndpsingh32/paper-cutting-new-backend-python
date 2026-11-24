"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    APP_NAME: str = "Paper Cutting Optimization Service"
    APP_ENV: Literal["development", "testing", "production"] = "development"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"
    HOST: str = "0.0.0.0"
    PORT: int = Field(default=8001, gt=0, le=65535)
    LOG_LEVEL: str = "INFO"
    CORS_ORIGINS: str = "http://localhost:3000,http://localhost:5173"
    REQUEST_TIMEOUT_SECONDS: int = Field(default=120, gt=0)
    MAX_REQUEST_SIZE_MB: int = Field(default=5, gt=0)

    DB_CLIENT: str = "pg"
    DB_HOST: str = "127.0.0.1"
    DB_PORT: int = Field(default=5432, gt=0, le=65535)
    DB_NAME: str = "paper_roll_cutting"
    DB_USER: str = "crm_user"
    DB_PASSWORD: str = ""
    DB_POOL_MIN: int = Field(default=2, ge=0)
    DB_POOL_MAX: int = Field(default=10, gt=0)
    TZ: str = "Asia/Kolkata"

    @field_validator("LOG_LEVEL")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        """Validate log level against supported values."""
        normalized = value.upper()
        allowed = {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"}
        if normalized not in allowed:
            msg = f"LOG_LEVEL must be one of {sorted(allowed)}"
            raise ValueError(msg)
        return normalized

    @field_validator("API_V1_PREFIX")
    @classmethod
    def validate_api_prefix(cls, value: str) -> str:
        """Ensure API prefix is a valid path segment."""
        if not value.startswith("/"):
            msg = "API_V1_PREFIX must start with '/'"
            raise ValueError(msg)
        return value.rstrip("/") or "/"

    @property
    def cors_origins_list(self) -> list[str]:
        """Return configured CORS origins as a cleaned list."""
        origins = [origin.strip() for origin in self.CORS_ORIGINS.split(",")]
        return [origin for origin in origins if origin]

    @property
    def max_request_size_bytes(self) -> int:
        """Return maximum request body size in bytes."""
        return self.MAX_REQUEST_SIZE_MB * 1024 * 1024

    @property
    def is_production(self) -> bool:
        """Check whether the application is running in production."""
        return self.APP_ENV == "production"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached settings instance."""
    return Settings()
