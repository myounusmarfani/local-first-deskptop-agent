from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ASSISTANT_",
        env_file=".env",
        extra="ignore",
    )

    openrouter_api_key: str | None = None
    openrouter_model: str = "openai/gpt-4o-mini"
    data_dir: Path = Path("data/memory/session")

    @property
    def database_path(self) -> Path:
        return self.data_dir / "assistant.sqlite3"


@lru_cache
def get_settings() -> Settings:
    return Settings()
