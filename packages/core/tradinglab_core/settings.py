from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TL_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://tl:tl@localhost:5432/tradinglab"
    redis_url: str = "redis://localhost:6379/0"
    # "fixtures" serves the recorded prototype data set; "database" serves ingested data.
    data_mode: Literal["fixtures", "database"] = "database"
    fixtures_dir: Path = REPO_ROOT / "tests" / "fixtures"
    # Serve connectors from recorded fixtures instead of the network (local development).
    connector_replay: bool = False
    # A Finnhub sweep is one request per equity plus two market feeds.
    max_pages_per_run: int = 25
    finnhub_api_key: str | None = None
    alphavantage_api_key: str | None = None
    # Reddit "script"/"web" app credentials for app-only OAuth (client_credentials grant).
    reddit_client_id: str | None = None
    reddit_client_secret: str | None = None
    # X API v2 app bearer token.
    x_bearer_token: str | None = None
    sentiment_backend: Literal["lexicon", "claude_cli"] = "lexicon"
    claude_cli_model: str | None = None
    # Price data falls back to recorded fixtures when the live provider is unreachable.
    price_fixture_fallback: bool = True
    cors_origins: list[str] = ["http://localhost:3000"]
    # Data older than this is labelled stale wherever it is shown.
    stale_after_minutes: int = 180


@lru_cache
def get_settings() -> Settings:
    return Settings()
