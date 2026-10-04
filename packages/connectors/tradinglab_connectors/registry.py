import httpx

from tradinglab_connectors.base import SourceAdapter
from tradinglab_connectors.gdelt import GdeltAdapter
from tradinglab_connectors.replay import replay_client
from tradinglab_core.settings import Settings

USER_AGENT = "tradinglab-research/0.1 (+https://github.com/cinnamon-cicada/tradinglab)"


def build_adapter(source_key: str, settings: Settings) -> SourceAdapter:
    """Adapters exist only for sources whose access and storage rules are documented."""
    if source_key != GdeltAdapter.source_key:
        raise LookupError(f"No adapter is enabled for {source_key}")
    if settings.connector_replay:
        client = replay_client(settings.fixtures_dir)
    else:
        client = httpx.Client(timeout=30, headers={"User-Agent": USER_AGENT}, follow_redirects=True)
    return GdeltAdapter(client)
