from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "CEBE - Simulador de Emergencias"
    APP_VERSION: str = "1.0.0"
    APP_ENV: str = "development"
    DEBUG: bool = False

    DATABASE_URL: str

    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4.1-mini"
    AI_DAILY_LIMIT: int = Field(default=20, ge=0, le=1000)
    EVALUATION_API_KEY: str = ""
    TRAINING_API_KEY: str = ""
    UNITY_AUTO_EVALUATE: bool = False

    AUTH_JWT_SECRET: str = ""
    AUTH_ACCESS_MINUTES: int = Field(default=30, ge=5, le=120)
    AUTH_PUBLIC_REGISTRATION: bool = False
    AUTH_ACCOUNT_EVALUATION: bool = False
    AI_ACCOUNT_DAILY_LIMIT: int = Field(default=3, ge=0, le=100)

    N8N_WEBHOOK_URL: str = ""
    N8N_WEBHOOK_SECRET: str = ""

    CORS_ORIGINS: list[str] = ["http://localhost:5173"]

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
