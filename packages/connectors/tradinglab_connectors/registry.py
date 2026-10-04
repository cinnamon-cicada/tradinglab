import httpx

from tradinglab_connectors.alphavantage import AlphaVantageAdapter
from tradinglab_connectors.base import SourceAdapter
from tradinglab_connectors.finnhub import FinnhubAdapter
from tradinglab_connectors.replay import replay_client
from tradinglab_core.settings import Settings

USER_AGENT = "tradinglab-research/0.1 (+https://github.com/cinnamon-cicada/tradinglab)"


def build_adapter(source_key: str, settings: Settings) -> SourceAdapter:
    """Adapters exist only for sources whose access and storage rules are documented."""
    adapters = {
        FinnhubAdapter.source_key: (FinnhubAdapter, settings.finnhub_api_key),
        AlphaVantageAdapter.source_key: (AlphaVantageAdapter, settings.alphavantage_api_key),
    }
    if source_key not in adapters:
        raise LookupError(f"No adapter is enabled for {source_key}")
    adapter, key = adapters[source_key]
    if settings.connector_replay:
        return adapter(replay_client(settings.fixtures_dir, source_key), "replay")
    headers = {"User-Agent": USER_AGENT}
    if source_key == FinnhubAdapter.source_key and key:
        headers["X-Finnhub-Token"] = key  # a header keeps the key out of logged URLs
    return adapter(httpx.Client(timeout=30, headers=headers, follow_redirects=True), key)
