from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration read from environment variables (12-factor)."""

    model_config = SettingsConfigDict(extra="ignore")

    database_url: str
    log_level: str = "INFO"
    # Pool de connexions par réplica, selon les limites de PostgreSQL
    db_pool_size: int = 10
    db_max_overflow: int = 10
    db_pool_timeout_s: float = 5.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
