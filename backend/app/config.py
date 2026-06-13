"""Налаштування застосунку KODA."""
from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Конфігурація, що читається з оточення або .env."""

    model_config = SettingsConfigDict(env_prefix="KODA_", env_file=".env", extra="ignore")

    app_name: str = "KODA"
    # SQLite за замовчуванням для миттєвого запуску; PostgreSQL — у продакшені.
    database_url: str = "sqlite:///./koda.db"
    secret_key: str = "change-me-in-production-koda-secret-key"
    access_token_expire_minutes: int = 60 * 24
    algorithm: str = "HS256"
    # Автоматично наповнювати БД демо-даними під час старту, якщо вона порожня.
    seed_on_startup: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
