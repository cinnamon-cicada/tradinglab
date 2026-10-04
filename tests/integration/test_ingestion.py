from datetime import UTC, datetime

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from tradinglab_api.db_store import DatabaseStore
from tradinglab_api.main import create_app
from tradinglab_connectors import gdelt
from tradinglab_connectors.base import RetryPolicy
from tradinglab_connectors.gdelt import GdeltAdapter
from tradinglab_connectors.replay import gdelt_handler, replay_client
from tradinglab_database.models import ContentItem, SourceState
from tradinglab_database.session import session_scope
from tradinglab_worker.jobs import ingest_source

NOW = datetime(2026, 10, 3, 12, 0, tzinfo=UTC)
NO_WAIT = RetryPolicy(attempts=3, base_delay=0, max_delay=0)


def count_items(settings) -> int:
    with session_scope(settings.database_url) as s:
        return s.scalar(select(func.count()).select_from(ContentItem))


def replay_adapter(settings, now=NOW):
    return GdeltAdapter(replay_client(settings.fixtures_dir), now=now)


def test_ingest_is_idempotent_and_deduplicates(settings):
    first = ingest_source("news:gdelt", settings, replay_adapter(settings), NOW, NO_WAIT)
    # 41 recorded articles, one of which is a tracking-parameter duplicate.
    assert (first.status, first.fetched, first.new) == ("ok", 41, 40)
    second = ingest_source("news:gdelt", settings, replay_adapter(settings), NOW, NO_WAIT)
    assert (second.new, second.updated) == (0, 0)
    assert count_items(settings) == 40


def test_cursor_resumes_across_capped_pages(settings, monkeypatch):
    monkeypatch.setattr(gdelt, "MAX_RECORDS", 15)
    report = ingest_source("news:gdelt", settings, replay_adapter(settings), NOW, NO_WAIT)
    assert report.pages >= 3 and report.new == 40


def test_changed_item_is_updated_not_duplicated(settings):
    ingest_source("news:gdelt", settings, replay_adapter(settings), NOW, NO_WAIT)
    handler = gdelt_handler(settings.fixtures_dir)

    def edited(request):
        body = handler(request).json()
        body["articles"][-1]["title"] += " (updated)"
        return httpx.Response(200, json=body)

    adapter = GdeltAdapter(httpx.Client(transport=httpx.MockTransport(edited)), now=NOW)
    with session_scope(settings.database_url) as s:  # force a re-read of the whole window
        s.get(SourceState, "news:gdelt").cursor = None
    report = ingest_source("news:gdelt", settings, adapter, NOW, NO_WAIT)
    assert (report.new, report.updated) == (0, 1)
    assert count_items(settings) == 40


def test_transient_failures_retry_with_provider_backoff(settings, monkeypatch):
    calls = {"n": 0}
    throttled = (settings.fixtures_dir / "gdelt" / "throttled.txt").read_text()

    def flaky(request):
        calls["n"] += 1
        return (
            httpx.Response(200, text=throttled)
            if calls["n"] < 3
            else gdelt_handler(settings.fixtures_dir)(request)
        )

    adapter = GdeltAdapter(httpx.Client(transport=httpx.MockTransport(flaky)), now=NOW)
    sleeps = []
    monkeypatch.setattr("tradinglab_connectors.base.time.sleep", sleeps.append)
    report = ingest_source(
        "news:gdelt", settings, adapter, NOW, RetryPolicy(attempts=3, base_delay=0, max_delay=10)
    )
    assert report.status == "ok" and calls["n"] == 3 and sleeps == [5.0, 5.0]


@pytest.mark.parametrize(
    ("response", "status"),
    [(httpx.Response(503), "degraded"), (httpx.Response(401, text="nope"), "degraded")],
)
def test_failures_are_visible_in_data_health(settings, response, status):
    adapter = GdeltAdapter(httpx.Client(transport=httpx.MockTransport(lambda r: response)), now=NOW)
    report = ingest_source("news:gdelt", settings, adapter, NOW, NO_WAIT)
    assert report.status == "error"
    # A source in backoff is skipped rather than hammered.
    assert ingest_source("news:gdelt", settings, adapter, NOW, NO_WAIT).status == "backing_off"

    client = TestClient(create_app(settings, DatabaseStore(settings, clock=lambda: NOW)))
    health = {h["id"]: h for h in client.get("/api/sources/health").json()["items"]}
    gd = health["news:gdelt"]
    assert gd["error_count_24h"] == 1 and gd["last_error"] and gd["status"] in {"down", status}
    assert health["reddit:stocks"]["status"] == "disabled"


def test_health_reports_freshness_after_success(settings):
    ingest_source("news:gdelt", settings, replay_adapter(settings), NOW, NO_WAIT)
    client = TestClient(create_app(settings, DatabaseStore(settings, clock=lambda: NOW)))
    gd = next(h for h in client.get("/api/sources/health").json()["items"] if h["id"] == "news:gdelt")
    assert gd["last_success_at"] and gd["items_24h"] == 40 and gd["error_count_24h"] == 0
    assert gd["lag_minutes"] is not None and gd["lag_minutes"] >= 0


def test_unknown_source_has_no_adapter(settings):
    from tradinglab_connectors.registry import build_adapter

    with pytest.raises(LookupError):
        build_adapter("x:elonmusk", settings)
