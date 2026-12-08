from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from tradinglab_api.db_store import DatabaseStore
from tradinglab_api.main import create_app
from tradinglab_connectors.alphavantage import AlphaVantageAdapter
from tradinglab_connectors.base import RetryPolicy
from tradinglab_connectors.finnhub import FinnhubAdapter
from tradinglab_connectors.registry import build_adapter
from tradinglab_connectors.replay import alphavantage_handler, finnhub_handler, replay_client
from tradinglab_database.models import ContentItem, Source, SourceState
from tradinglab_database.repositories import CatalogRepository
from tradinglab_database.session import session_scope
from tradinglab_worker.jobs import ingest_news, ingest_source

NOW = datetime(2026, 10, 3, 12, 0, tzinfo=UTC)
NO_WAIT = RetryPolicy(attempts=1, base_delay=0, max_delay=0)
FINNHUB_UNIQUE = 33  # 34 recorded entries, one a tracking-parameter duplicate; AMD/NVDA story served twice
AV_TOTAL, AV_OVERLAP = 8, 3


def count_items(settings, source=None) -> int:
    with session_scope(settings.database_url) as s:
        stmt = select(func.count()).select_from(ContentItem)
        if source:
            stmt = stmt.where(ContentItem.source_id == source)
        return s.scalar(stmt)


def finnhub(settings, now=NOW, handler=None):
    client = httpx.Client(transport=httpx.MockTransport(handler)) if handler else None
    return FinnhubAdapter(client or replay_client(settings.fixtures_dir, "news:finnhub"), "key", now=now)


def alphavantage(settings, now=NOW, handler=None):
    client = httpx.Client(transport=httpx.MockTransport(handler)) if handler else None
    return AlphaVantageAdapter(
        client or replay_client(settings.fixtures_dir, "news:alphavantage"), "key", now=now
    )


def health(settings, now=NOW) -> dict:
    client = TestClient(create_app(settings, DatabaseStore(settings, clock=lambda: now)))
    return {h["id"]: h for h in client.get("/api/sources/health").json()["items"]}


def test_finnhub_sweep_is_idempotent_and_deduplicates(settings):
    first = ingest_source("news:finnhub", settings, finnhub(settings), NOW, NO_WAIT)
    assert (first.status, first.new) == ("ok", FINNHUB_UNIQUE)
    assert first.pages == 13  # 11 equities + general + crypto
    second = ingest_source("news:finnhub", settings, finnhub(settings), NOW, NO_WAIT)
    assert (second.new, second.updated) == (0, 0)
    assert count_items(settings) == FINNHUB_UNIQUE
    with session_scope(settings.database_url) as s:
        item = s.scalars(select(ContentItem).where(ContentItem.title.like("Tesla faces NHTSA%"))).one()
        assert (
            item.text.startswith("The National Highway Traffic Safety Administration")
            and item.author == "Reuters"
        )


def test_rate_limited_sweep_resumes_where_it_stopped(settings):
    replay = finnhub_handler(settings.fixtures_dir)
    calls = []

    def limited_once(request):
        calls.append(request.url.params.get("symbol") or request.url.params.get("category"))
        if calls[-1] == "MSFT" and calls.count("MSFT") == 1:
            return httpx.Response(429)
        return replay(request)

    first = ingest_source("news:finnhub", settings, finnhub(settings, handler=limited_once), NOW, NO_WAIT)
    assert first.status == "rate_limited" and 0 < first.new < FINNHUB_UNIQUE
    later = NOW + timedelta(minutes=10)  # past the backoff window
    second = ingest_source("news:finnhub", settings, finnhub(settings, later, limited_once), later, NO_WAIT)
    assert second.status == "ok" and first.new + second.new == FINNHUB_UNIQUE
    assert calls.index("MSFT") > 0 and calls[calls.index("MSFT") + 1] == "MSFT"  # resumed at MSFT, not AAPL


def test_falls_back_to_alpha_vantage_when_finnhub_runs_out(settings):
    exhausted = finnhub(settings, handler=lambda r: httpx.Response(429))
    adapters = {"news:finnhub": exhausted, "news:alphavantage": alphavantage(settings)}
    primary, fallback = ingest_news(settings, adapters, NOW, NO_WAIT)
    assert primary.status == "rate_limited"
    assert (fallback.source_key, fallback.status, fallback.new) == ("news:alphavantage", "ok", AV_TOTAL)
    # While Finnhub backs off, the next run goes straight to the fallback without calling Finnhub.
    reports = ingest_news(settings, adapters, NOW + timedelta(seconds=30), NO_WAIT)
    assert [r.status for r in reports] == ["backing_off", "ok"] and reports[1].new == 0

    sources = health(settings)
    assert sources["news:finnhub"]["status"] == "down" and "429" in sources["news:finnhub"]["last_error"]
    assert sources["news:alphavantage"]["status"] == "ok"


def test_healthy_finnhub_leaves_alpha_vantage_on_standby(settings):
    adapters = {"news:finnhub": finnhub(settings), "news:alphavantage": alphavantage(settings)}
    [report] = ingest_news(settings, adapters, NOW, NO_WAIT)
    assert report.status == "ok"
    sources = health(settings)
    assert sources["news:alphavantage"]["status"] == "idle"
    assert sources["news:finnhub"]["items_24h"] == FINNHUB_UNIQUE


def test_fallback_does_not_duplicate_articles_the_primary_stored(settings):
    ingest_source("news:finnhub", settings, finnhub(settings), NOW, NO_WAIT)
    report = ingest_source("news:alphavantage", settings, alphavantage(settings), NOW, NO_WAIT)
    assert report.new == AV_TOTAL - AV_OVERLAP
    assert count_items(settings) == FINNHUB_UNIQUE + AV_TOTAL - AV_OVERLAP


def test_alpha_vantage_quota_message_is_a_rate_limit(settings):
    quota = (settings.fixtures_dir / "alphavantage" / "rate_limited.json").read_text()
    adapter = alphavantage(settings, handler=lambda r: httpx.Response(200, text=quota))
    report = ingest_source("news:alphavantage", settings, adapter, NOW, NO_WAIT)
    assert report.status == "rate_limited"
    with session_scope(settings.database_url) as s:
        assert s.get(SourceState, "news:alphavantage").backoff_until == NOW + timedelta(hours=1)


def test_alpha_vantage_resumes_from_cursor(settings):
    replay = alphavantage_handler(settings.fixtures_dir)
    seen = []

    def record(request):
        seen.append(request.url.params["time_from"])
        return replay(request)

    ingest_source("news:alphavantage", settings, alphavantage(settings, handler=record), NOW, NO_WAIT)
    again = ingest_source("news:alphavantage", settings, alphavantage(settings, handler=record), NOW, NO_WAIT)
    assert again.new == 0 and seen[1] > seen[0]


def test_changed_item_is_updated_not_duplicated(settings):
    ingest_source("news:finnhub", settings, finnhub(settings), NOW, NO_WAIT)
    replay = finnhub_handler(settings.fixtures_dir)

    def edited(request):
        body = replay(request).json()
        for article in body:
            if article["headline"].startswith("Tesla faces"):
                article["summary"] += " The company said it is cooperating."
        return httpx.Response(200, json=body)

    with session_scope(settings.database_url) as s:  # force a full re-sweep
        s.get(SourceState, "news:finnhub").cursor = None
    report = ingest_source("news:finnhub", settings, finnhub(settings, handler=edited), NOW, NO_WAIT)
    assert (report.new, report.updated) == (0, 1)
    assert count_items(settings) == FINNHUB_UNIQUE


@pytest.mark.parametrize("response", [httpx.Response(503), httpx.Response(401, text="Invalid API key")])
def test_failures_are_visible_in_data_health(settings, response):
    adapter = finnhub(settings, handler=lambda r: response)
    report = ingest_source("news:finnhub", settings, adapter, NOW, NO_WAIT)
    assert report.status == "error"
    assert ingest_source("news:finnhub", settings, adapter, NOW, NO_WAIT).status == "backing_off"
    sources = health(settings)
    assert sources["news:finnhub"]["error_count_24h"] == 1 and sources["news:finnhub"]["last_error"]
    assert sources["reddit:stocks"]["status"] == "disabled"


def test_missing_api_key_is_reported_not_crashed(settings):
    live = settings.model_copy(update={"connector_replay": False, "finnhub_api_key": None})
    report = ingest_source("news:finnhub", live, build_adapter("news:finnhub", live), NOW, NO_WAIT)
    assert report.status == "error" and "TL_FINNHUB_API_KEY" in report.error


def test_retired_sources_are_disabled_and_unknown_sources_have_no_adapter(settings):
    with session_scope(settings.database_url) as s:
        s.add(Source(id="news:gdelt", kind="news", name="GDELT", weight=1.0, enabled=True))
    with session_scope(settings.database_url) as s:
        CatalogRepository(s).sync()
        assert s.get(Source, "news:gdelt").enabled is False
    with pytest.raises(LookupError):
        build_adapter("news:gdelt", settings)
