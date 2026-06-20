"""
Centralized configuration loaded from environment variables.
Uses pydantic-settings so values are typed and validated at startup.
"""
from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Google Maps
    GOOGLE_MAPS_BACKEND_API_KEY: str

    # Ollama
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.1:8b"

    # Security / limits
    ALLOWED_ORIGINS: str = "http://localhost:4200"
    RATE_LIMIT_CHAT: str = "20/minute"
    MAX_PLACES_RESULTS: int = 8
    PLACES_CACHE_TTL: int = 300
    DAILY_MAPS_CALL_CAP: int = 2000

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    @property
    def allowed_origins_list(self) -> List[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
