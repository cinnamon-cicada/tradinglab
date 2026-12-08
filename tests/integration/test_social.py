"""Reddit and X connectors: per-source isolation, cursors, edits, deletions, and shared quotas."""

from datetime import UTC, datetime, timedelta

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import select

from tradinglab_api.db_store import DatabaseStore
from tradinglab_api.main import create_app
from tradinglab_connectors.base import RetryPolicy
from tradinglab_connectors.reddit import RedditAdapter
from tradinglab_connectors.replay import reddit_handler, replay_client, x_handler
from tradinglab_connectors.x import XAdapter
from tradinglab_core.catalog import SOURCES
from tradinglab_database.models import ContentItem
from tradinglab_database.session import session_scope
from tradinglab_worker.jobs import ingest_news, ingest_social, ingest_source, set_sources_enabled

NOW = datetime(2026, 10, 3, 12, 0, tzinfo=UTC)
NO_WAIT = RetryPolicy(attempts=1, base_delay=0, max_delay=0)


def reddit(settings, community="stocks", now=NOW, handler=None):
    client = httpx.Client(transport=httpx.MockTransport(handler)) if handler else None
    return RedditAdapter(
        client or replay_client(settings.fixtures_dir, "reddit"), community, "id", "secret", now
    )


def x(settings, handle="DeItaone", now=NOW, handler=None):
    client = httpx.Client(transport=httpx.MockTransport(handler)) if handler else None
    return XAdapter(client or replay_client(settings.fixtures_dir, "x"), handle, "token", now)


def social_adapters(settings, reddit_handler_override=None):
    out = {}
    for s in SOURCES:
        name = s.name.removeprefix("r/").removeprefix("@")
        if s.kind == "reddit":
            out[s.key] = reddit(settings, name, handler=reddit_handler_override)
        elif s.kind == "x":
            out[s.key] = x(settings, name)
    return out


def items(settings, source):
    with session_scope(settings.database_url) as s:
        rows = s.scalars(select(ContentItem).where(ContentItem.source_id == source)).all()
        return {r.external_id: (r.title, r.text, r.deleted, r.edited_at, r.published_at) for r in rows}


def health(settings, now=NOW) -> dict:
    client = TestClient(create_app(settings, DatabaseStore(settings, clock=lambda: now)))
    return {h["id"]: h for h in client.get("/api/sources/health").json()["items"]}


def test_social_sources_stay_off_until_enabled(settings):
    assert ingest_source("reddit:stocks", settings, reddit(settings), NOW, NO_WAIT).status == "disabled"
    assert set_sources_enabled("reddit:stocks", True, settings) == ["reddit:stocks"]
    assert len(set_sources_enabled("x", True, settings)) == sum(s.kind == "x" for s in SOURCES)
    sources = health(settings)
    assert (
        sources["reddit:stocks"]["status"] == "idle" and sources["reddit:investing"]["status"] == "disabled"
    )


def test_reddit_sweep_pages_to_the_floor_and_is_idempotent(settings):
    set_sources_enabled("reddit:stocks", True, settings)
    first = ingest_source("reddit:stocks", settings, reddit(settings), NOW, NO_WAIT)
    # Six posts, served three per page; the one older than the 2-day lookback (+6h overlap) is dropped.
    assert (first.status, first.new, first.pages) == ("ok", 5, 2)
    second = ingest_source("reddit:stocks", settings, reddit(settings), NOW, NO_WAIT)
    assert (second.new, second.updated, second.pages) == (0, 0, 1)  # stops once past the overlap
    stored = items(settings, "reddit:stocks")
    assert "t3_rs006" not in stored
    title, text, deleted, _, _ = stored["t3_rs005"]
    assert deleted and title is None and text == "[removed]"  # nothing withdrawn is retained
    assert health(settings)["reddit:stocks"]["rate_limit_remaining"] == 99


def test_reddit_edits_and_later_deletions_update_in_place(settings):
    set_sources_enabled("reddit:wallstreetbets", True, settings)
    ingest_source("reddit:wallstreetbets", settings, reddit(settings, "wallstreetbets"), NOW, NO_WAIT)
    assert items(settings, "reddit:wallstreetbets")["t3_rw002"][3] == NOW - timedelta(hours=1)
    replay = reddit_handler(settings.fixtures_dir)

    def author_deleted_rw001(request):
        response = replay(request)
        if request.url.path.endswith("/access_token"):
            return response
        body = response.json()
        for child in body["data"]["children"]:
            if child["data"]["id"] == "rw001":
                child["data"].update(selftext="[deleted]", author="[deleted]")
        return httpx.Response(200, json=body)

    later = NOW + timedelta(hours=1)
    adapter = reddit(settings, "wallstreetbets", later, author_deleted_rw001)
    report = ingest_source("reddit:wallstreetbets", settings, adapter, later, NO_WAIT)
    assert (report.new, report.updated) == (0, 1)
    assert items(settings, "reddit:wallstreetbets")["t3_rw001"][2] is True


def test_x_timeline_uses_since_id_and_folds_edits_into_the_original(settings):
    set_sources_enabled("x:deitaone", True, settings)
    first = ingest_source("x:deitaone", settings, x(settings), NOW, NO_WAIT)
    assert (first.status, first.new) == ("ok", 2)  # the 200-hour-old post is outside the lookback
    stored = items(settings, "x:deitaone")
    edited = next(v for v in stored.values() if v[3] is not None)
    assert edited[1].startswith("MONDELEZ CUTS GUIDANCE")
    assert abs(edited[4] - (NOW - timedelta(hours=8))) < timedelta(seconds=1)  # original post time
    assert edited[3] == NOW - timedelta(hours=6)

    replay = x_handler(settings.fixtures_dir)
    seen = []

    def edit_again(request):
        seen.append(dict(request.url.params))
        response = replay(request)
        if "/tweets" not in request.url.path:
            return response
        if "since_id" in request.url.params:
            post = {
                "id": str(int(request.url.params["since_id"]) + 1),
                "text": "CHEVRON SHARES RISE AFTER RECORD PRODUCTION, BEATS ESTIMATES (UPDATED)",
                "created_at": (NOW - timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                "lang": "en",
            }
            chevron = next(k for k, v in stored.items() if v[1].startswith("CHEVRON"))
            post["edit_history_tweet_ids"] = [chevron, post["id"]]
            return httpx.Response(200, json={"data": [post], "meta": {"newest_id": post["id"]}})
        return response

    again = ingest_source("x:deitaone", settings, x(settings, handler=edit_again), NOW, NO_WAIT)
    assert (again.new, again.updated) == (0, 1)
    assert "since_id" in seen[-1] and "start_time" not in seen[-1]
    assert len(items(settings, "x:deitaone")) == 2


def test_unknown_x_account_fails_alone(settings):
    set_sources_enabled("x", True, settings)
    reports = {r.source_key: r for r in ingest_social(settings, social_adapters(settings), NOW, NO_WAIT)}
    assert reports["x:deitaone"].status == "ok" and reports["x:elonmusk"].status == "ok"
    assert reports["x:jimcramer"].status == "error" and "Could not find user" in reports["x:jimcramer"].error
    assert all(r.status == "disabled" for k, r in reports.items() if k.startswith("reddit:"))


def test_reddit_quota_defers_the_rest_of_reddit_but_not_x_or_news(settings):
    set_sources_enabled("reddit", True, settings)
    set_sources_enabled("x:deitaone", True, settings)
    replay = reddit_handler(settings.fixtures_dir)

    def wsb_throttled(request):
        if "/r/wallstreetbets/" in request.url.path:
            return httpx.Response(429, headers={"x-ratelimit-reset": "120"})
        return replay(request)

    reports = ingest_social(settings, social_adapters(settings, wsb_throttled), NOW, NO_WAIT)
    status = {r.source_key: r.status for r in reports}
    assert status["reddit:stocks"] == status["reddit:investing"] == "ok"
    assert status["reddit:wallstreetbets"] == "rate_limited"
    assert {status[f"reddit:{c}"] for c in ("options", "daytrading", "bogleheads")} == {"deferred"}
    assert status["x:deitaone"] == "ok"
    assert [r.status for r in ingest_news(settings, None, NOW, NO_WAIT)] == ["ok"]  # news is unaffected
    sources = health(settings)
    assert sources["reddit:wallstreetbets"]["status"] == "down"
    assert sources["reddit:wallstreetbets"]["rate_limit_remaining"] == 0
    assert sources["reddit:stocks"]["status"] == "ok"


def test_missing_reddit_credentials_are_reported(settings):
    from tradinglab_connectors.registry import build_adapter

    set_sources_enabled("reddit:stocks", True, settings)
    live = settings.model_copy(update={"connector_replay": False})
    report = ingest_source("reddit:stocks", live, build_adapter("reddit:stocks", live), NOW, NO_WAIT)
    assert report.status == "error" and "TL_REDDIT_CLIENT_ID" in report.error


def test_social_items_flow_into_narratives_with_a_visible_source_mix(settings):
    from tradinglab_analysis.sentiment import LexiconScorer
    from tradinglab_connectors.finnhub import FinnhubAdapter
    from tradinglab_worker.jobs import aggregate, analyze_pending

    scorer = LexiconScorer()
    set_sources_enabled("reddit:wallstreetbets", True, settings)
    set_sources_enabled("reddit:stocks", True, settings)
    set_sources_enabled("x:unusual_whales", True, settings)
    news = FinnhubAdapter(replay_client(settings.fixtures_dir, "news:finnhub"), "key", now=NOW)
    ingest_source("news:finnhub", settings, news, NOW, NO_WAIT)
    ingest_social(settings, social_adapters(settings), NOW, NO_WAIT)
    analyze_pending(settings, scorer)
    aggregate(settings, scorer, NOW)

    client = TestClient(create_app(settings, DatabaseStore(settings, clock=lambda: NOW)))
    week = client.get("/api/signals", params={"time_range": "7d", "asset": "NVDA"}).json()["items"]
    nvda = next(n for n in week if n["id"] == "nvda")
    assert set(nvda["source_mix"]) == {"news", "reddit", "x"}
    evidence = client.get("/api/narratives/nvda/evidence", params={"limit": 100}).json()["items"]
    assert {e["source_name"] for e in evidence} >= {"r/wallstreetbets", "@unusual_whales"}
    # The removed r/stocks post never reaches analysis or evidence.
    tsla = client.get("/api/narratives/tsla/evidence", params={"limit": 100}).json()["items"]
    assert all("probe widens" not in (e["title"] or "") for e in tsla)
    market = client.get("/api/market", params={"time_range": "7d"}).json()
    days = market["reaction"]["history"]
    assert all(d["items"] == sum(d["source_mix"].values()) for d in days)
    assert {"news", "reddit", "x"} == {k for d in days for k in d["source_mix"]}
