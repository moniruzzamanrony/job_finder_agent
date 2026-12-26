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

    # Claude Code CLI (app/ai/claude_llm.py)
    claude_model: str | None = None  # e.g. sonnet; not set: the CLI's default
    claude_timeout_seconds: float = Field(default=120, gt=0)

    # Job portal APIs. A portal whose key is not set is skipped when collecting jobs.
    jooble_api_key: str | None = None  # free key; a jooble.org key covers US jobs
    adzuna_app_id: str | None = None
    adzuna_app_key: str | None = None
    adzuna_country: str = "us"  # Adzuna country code, e.g. us, gb, de, in
    job_search_location: str = ""  # Jooble requires a location field; empty means anywhere

    # Browser pilot (app/tools/browser_pilot)
    browser_headless: bool = True  # false shows the browser window
    browser_channel: str | None = None  # "chrome" uses the installed Google Chrome
    # Named profiles hold logged-in cookies: keep this folder out of Git and backups.
    # Used when a request names no profile; not set: a temporary one. This is the pilot's own
    # profile, not the one in your Chrome: Chrome doesn't allow automating that folder.
    browser_profile: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{0,50}$")
    browser_profile_dir: Path = Path("local-data/browser-profiles")
    browser_user_agent: str | None = None  # not set: the browser's own
    browser_locale: str | None = None  # e.g. en-US
    browser_timezone: str | None = None  # e.g. Asia/Dhaka
    browser_proxy_server: str | None = None  # e.g. http://proxy.example.com:3128
    browser_proxy_username: str | None = None
    browser_proxy_password: str | None = None
    browser_pace: float = Field(default=1.0, ge=0, le=10)  # 2 is twice as slow, 0 never waits
    browser_max_sessions: int = Field(default=3, gt=0)
    browser_idle_minutes: float = Field(default=15, gt=0)  # then the session is closed
    # Lets callers open localhost and private network addresses: local development only.
    browser_allow_private_urls: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
