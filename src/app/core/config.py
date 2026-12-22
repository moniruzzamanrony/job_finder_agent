from functools import lru_cache
from importlib.metadata import version
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App settings, read from environment variables and the .env file.

    Real environment variables win over values in .env. Names are matched
    case-insensitively, so APP_NAME in .env fills app_name here.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Job Finder Agent Backend"
    # Read from pyproject.toml, so the version is written in one place only.
    app_version: str = Field(default_factory=lambda: version("job-finder-agent-backend"))
    debug: bool = False
    host: str = "127.0.0.1"
    port: int = 8000

    # postgresql+psycopg:// tells SQLAlchemy to use the psycopg 3 driver.
    database_url: str = "postgresql+psycopg://root:password@localhost:5432/job_finder_agent_db"

    # Relative paths are resolved from the folder the server is started in.
    # local-data/ is ignored by the repo's .gitignore, so uploads never enter Git.
    profile_image_dir: Path = Path("local-data/profile-images")
    max_image_size_mb: int = Field(default=2, gt=0)

    # model settings
    ollama_base_url: str = "http://localhost:12434"
    model_name: str = "ai/qwen3:8B-Q4_K_M"
    ollama_temperature: float = 0.7
    max_tokens: int = 2048


@lru_cache
def get_settings() -> Settings:
    return Settings()
