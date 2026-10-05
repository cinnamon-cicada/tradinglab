"""The API in database mode serves pipeline output through the same contracts as fixture mode."""

from datetime import UTC, datetime

import httpx
import pytest
from fastapi.testclient import TestClient

from tradinglab_api.db_store import DatabaseStore
from tradinglab_api.main import create_app
from tradinglab_connectors.base import RetryPolicy
from tradinglab_connectors.finnhub import FinnhubAdapter
from tradinglab_core.schemas import MarketOverview, NarrativeDetail, SignalsResponse, TimelineResponse
from tradinglab_worker.jobs import fetch_prices, ingest_source

from .test_pipeline import DownProvider, run

NOW = datetime(2026, 10, 3, 12, 0, tzinfo=UTC)


@pytest.fixture
def client(settings):
    run(settings)
    fetch_prices(settings, DownProvider(), NOW)
    return TestClient(create_app(settings, DatabaseStore(settings, clock=lambda: NOW)))


def test_signals_rank_live_narratives(client):
    body = SignalsResponse.model_validate(client.get("/api/signals?time_range=7d").json())
    assert len(body.items) >= 8
    attention = [n.metrics.attention for n in body.items]
    assert attention == sorted(attention, reverse=True)
    assert all(sum(n.sparkline) == n.metrics.attention for n in body.items)
    assert all(sum(n.source_mix.values()) == n.metrics.attention for n in body.items)
    assert len({n.title for n in body.items}) == len(body.items)  # each headline titles one narrative
    assert max(n.metrics.source_diversity for n in body.items) > 1  # publishers count separately
    assert {"NVDA", "TSLA"} <= {o.value for o in body.filters.assets}
    only_tsla = client.get("/api/signals?time_range=7d&asset=TSLA").json()["items"]
    assert [n["id"] for n in only_tsla] == ["tsla"]


def test_detail_reaction_timeline_and_evidence_are_traceable(client):
    detail = NarrativeDetail.model_validate(client.get("/api/narratives/tsla").json())
    assert detail.analysis_version == "p2+lex-1" and detail.entities[0].symbol == "TSLA"
    assert detail.reaction and detail.reaction.symbol == "TSLA"
    assert any(d.price_return is not None for d in detail.reaction.history)

    timeline = TimelineResponse.model_validate(
        client.get("/api/narratives/tsla/timeline?time_range=7d").json()
    )
    assert len(timeline.buckets) == 168 and all(b.price_close for b in timeline.buckets[-48:])
    busy = [b for b in timeline.buckets if b.volume]
    evidence_total = len(client.get("/api/narratives/tsla/evidence?limit=100").json()["items"])
    assert sum(b.volume for b in busy) == evidence_total  # every counted item is inspectable

    bucket = busy[0]
    page = client.get("/api/narratives/tsla/evidence", params={"before": bucket.end.isoformat()}).json()[
        "items"
    ]
    assert page and all(e["published_at"] <= bucket.end.isoformat().replace("+00:00", "Z") for e in page)
    assert page[0]["url"].startswith("https://") and "TSLA" in page[0]["entities"]


def test_degraded_source_marks_signals_partial(settings, client):
    failing = FinnhubAdapter(
        httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(503))), "key", NOW
    )
    ingest_source("news:finnhub", settings, failing, NOW, RetryPolicy(attempts=1))
    body = client.get("/api/signals?time_range=7d").json()
    assert "partial" in body["flags"] and all("partial" in n["flags"] for n in body["items"])


def test_missing_narrative_and_entities(client):
    assert client.get("/api/narratives/nope").status_code == 404
    assert [e["symbol"] for e in client.get("/api/entities/search?q=tes").json()["items"]] == ["TSLA"]


def test_market_overview_from_stored_analysis_and_prices(client):
    body = MarketOverview.model_validate(client.get("/api/market?time_range=7d").json())
    assert body.symbol == "SPY" and body.name == "S&P 500"
    history = body.reaction.history
    assert history and sum(d.items for d in history) > 0
    assert any(d.price_return is not None for d in history)
    assert body.closes and all(p.close > 0 for p in body.closes)
    assert body.tickers[0].symbol == "SPY"
    tickers = {t.symbol: t for t in body.tickers}
    assert "FOMC" not in tickers  # macro entities trade through a proxy, not on the tape
    assert tickers["NVDA"].close and tickers["NVDA"].change is not None


def test_market_overview_for_a_selected_ticker_uses_its_narrative(client):
    body = MarketOverview.model_validate(client.get("/api/market?time_range=7d&symbol=NVDA").json())
    assert (body.symbol, body.name) == ("NVDA", "NVIDIA")
    narrative = client.get("/api/narratives/nvda").json()
    items = {d["day"]: d["items"] for d in narrative["reaction"]["history"]}
    assert body.reaction.history and all(
        items.get(d.day.isoformat()) == d.items for d in body.reaction.history
    )
    assert client.get("/api/market?symbol=FOMC").status_code == 404  # macro entities are not selectable
