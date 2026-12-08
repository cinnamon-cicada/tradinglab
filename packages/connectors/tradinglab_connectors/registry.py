import httpx

from tradinglab_connectors.alphavantage import AlphaVantageAdapter
from tradinglab_connectors.base import SourceAdapter
from tradinglab_connectors.finnhub import FinnhubAdapter
from tradinglab_connectors.reddit import RedditAdapter
from tradinglab_connectors.replay import replay_client
from tradinglab_connectors.x import XAdapter
from tradinglab_core.catalog import SOURCES_BY_KEY
from tradinglab_core.settings import Settings

USER_AGENT = "tradinglab-research/0.1 (+https://github.com/cinnamon-cicada/tradinglab)"


def build_adapter(source_key: str, settings: Settings) -> SourceAdapter:
    """Adapters exist only for sources whose access and storage rules are documented."""
    provider, _, name = source_key.partition(":")
    if source_key not in SOURCES_BY_KEY or provider not in ("news", "reddit", "x"):
        raise LookupError(f"No adapter is enabled for {source_key}")
    if settings.connector_replay:
        client = replay_client(settings.fixtures_dir, source_key)
    else:
        headers = {"User-Agent": USER_AGENT}
        if source_key == FinnhubAdapter.source_key and settings.finnhub_api_key:
            headers["X-Finnhub-Token"] = settings.finnhub_api_key  # a header keeps the key out of logged URLs
        client = httpx.Client(timeout=30, headers=headers, follow_redirects=True)
    # The catalog spells communities and handles as the providers do; keys are lower-cased.
    display = SOURCES_BY_KEY[source_key].name.removeprefix("r/").removeprefix("@")
    replay = settings.connector_replay
    if provider == "reddit":
        if replay:
            return RedditAdapter(client, display, "replay", "replay")
        return RedditAdapter(client, display, settings.reddit_client_id, settings.reddit_client_secret)
    if provider == "x":
        return XAdapter(client, display, "replay" if replay else settings.x_bearer_token)
    if source_key == FinnhubAdapter.source_key:
        return FinnhubAdapter(client, "replay" if replay else settings.finnhub_api_key)
    if source_key == AlphaVantageAdapter.source_key:
        return AlphaVantageAdapter(client, "replay" if replay else settings.alphavantage_api_key)
    raise LookupError(f"No adapter is enabled for {source_key}")
