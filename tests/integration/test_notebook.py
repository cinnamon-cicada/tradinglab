"""Research notebook persistence in PostgreSQL."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from tradinglab_analysis.sentiment import LexiconScorer
from tradinglab_api.db_store import DatabaseStore
from tradinglab_api.main import create_app
from tradinglab_connectors.base import RetryPolicy
from tradinglab_connectors.finnhub import FinnhubAdapter
from tradinglab_connectors.replay import replay_client
from tradinglab_worker.jobs import aggregate, analyze_pending, ingest_source

NOW = datetime(2026, 10, 3, 12, 0, tzinfo=UTC)
NO_WAIT = RetryPolicy(attempts=1, base_delay=0, max_delay=0)


def test_saved_snapshot_outlives_a_narrative_rebuild(settings):
    """Snapshots persist in PostgreSQL with the evidence as it stood when saved."""
    scorer = LexiconScorer()
    news = FinnhubAdapter(replay_client(settings.fixtures_dir, "news:finnhub"), "key", now=NOW)
    ingest_source("news:finnhub", settings, news, NOW, NO_WAIT)
    analyze_pending(settings, scorer)
    aggregate(settings, scorer, NOW)
    client = TestClient(create_app(settings, DatabaseStore(settings, clock=lambda: NOW)))
    snap = client.post(
        "/api/snapshots",
        json={"title": "Chips", "narrative_ids": ["nvda", "tsla"], "thesis": "AI capex holds"},
    ).json()
    assert snap["evidence"]["nvda"]

    aggregate(settings, scorer, NOW + timedelta(days=60))  # every narrative ages out of the window
    fresh = TestClient(create_app(settings, DatabaseStore(settings, clock=lambda: NOW)))
    assert fresh.get("/api/narratives/nvda").status_code == 404
    kept = fresh.get(f"/api/snapshots/{snap['id']}").json()
    assert kept["evidence"] == snap["evidence"] and kept["narratives"] == snap["narratives"]
    assert [s["id"] for s in fresh.get("/api/snapshots").json()["items"]] == [snap["id"]]
