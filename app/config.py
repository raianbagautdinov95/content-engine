from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ENV_FILE = PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    LLM_API_KEY: str = Field(default="")
    LLM_MODEL: str = Field(default="gpt-4o-mini")

    ELEVENLABS_API_KEY: str = Field(default="")
    ELEVENLABS_VOICE_ID_RU: str = Field(default="")
    ELEVENLABS_VOICE_ID_EN: str = Field(default="")

    HEYGEN_API_KEY: str = Field(default="")
    GITHUB_TOKEN: str = Field(default="")
    FAL_API_KEY: str = Field(default="")

    INSTAGRAM_ACCESS_TOKEN: str = Field(default="")
    INSTAGRAM_USER_ID: str = Field(default="")

    OUTPUTS_DIR: Path = Field(default=PROJECT_ROOT / "outputs")

    model_config = SettingsConfigDict(
        env_file=DEFAULT_ENV_FILE,
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def invalidate_settings() -> None:
    get_settings.cache_clear()
