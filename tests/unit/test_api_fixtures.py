"""Contract tests for the API served from the prototype fixture data set."""

from tradinglab_core.schemas import MarketOverview, SignalsResponse


def test_signals_ranked_by_requested_metric(fixture_client):
    for metric, key in [("attention", "attention"), ("source_diversity", "source_diversity")]:
        body = SignalsResponse.model_validate(fixture_client.get(f"/api/signals?rank_by={metric}").json())
        values = [getattr(n.metrics, key) for n in body.items]
        assert values == sorted(values, reverse=True)
        assert body.rank_by == metric


def test_signals_filters_and_paginates(fixture_client):
    nvda = fixture_client.get("/api/signals?asset=nvda").json()
    assert nvda["items"] and all("NVDA" in [e["symbol"] for e in n["entities"]] for n in nvda["items"])
    first = fixture_client.get("/api/signals?limit=3").json()
    second = fixture_client.get(f"/api/signals?limit=3&cursor={first['next_cursor']}").json()
    assert len(first["items"]) == 3
    assert not {n["id"] for n in first["items"]} & {n["id"] for n in second["items"]}
    assert fixture_client.get("/api/signals?min_diversity=999").json()["items"] == []


def test_detail_timeline_and_evidence(fixture_client):
    nid = fixture_client.get("/api/signals").json()["items"][0]["id"]
    detail = fixture_client.get(f"/api/narratives/{nid}").json()
    assert detail["reaction"]["history"] and detail["analysis_version"]
    hourly = fixture_client.get(f"/api/narratives/{nid}/timeline?time_range=24h").json()
    assert hourly["bucket"] == "hour" and len(hourly["buckets"]) == 24
    daily = fixture_client.get(f"/api/narratives/{nid}/timeline?time_range=30d").json()
    assert daily["bucket"] == "day" and "partial" in daily["flags"]
    cutoff = hourly["buckets"][5]["end"]
    ev = fixture_client.get(f"/api/narratives/{nid}/evidence", params={"before": cutoff, "limit": 5}).json()
    assert len(ev["items"]) == 5 and all(e["published_at"] <= cutoff for e in ev["items"])


def test_errors_use_stable_envelope(fixture_client):
    missing = fixture_client.get("/api/narratives/nope")
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "not_found"
    bad = fixture_client.get("/api/signals?rank_by=vibes")
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "invalid_request"
    cursor = fixture_client.get("/api/signals?cursor=%%%")
    assert cursor.status_code == 400 and cursor.json()["error"]["code"] == "bad_request"
    naive = fixture_client.get("/api/narratives/fed-cut-odds/evidence?before=2026-10-01T00:00:00")
    assert naive.status_code == 400


def test_entity_search_and_health(fixture_client):
    hits = fixture_client.get("/api/entities/search?q=nvid").json()["items"]
    assert [h["symbol"] for h in hits] == ["NVDA"]
    health = fixture_client.get("/api/sources/health").json()["items"]
    assert {h["status"] for h in health} >= {"ok", "degraded"}


def test_market_overview_drives_the_main_chart(fixture_client):
    month = MarketOverview.model_validate(fixture_client.get("/api/market").json())
    assert month.symbol == "SPY" and month.closes and month.reaction.history
    assert all(d.symbol == "SPY" for d in month.reaction.history)
    assert {t.symbol for t in month.tickers} >= {"NVDA", "TSLA"}
    assert month.tickers[0].symbol == "SPY"  # the benchmark leads and is the default selection
    assert all(t.narrative_id for t in month.tickers[1:])
    week = fixture_client.get("/api/market?time_range=7d").json()
    assert len(week["closes"]) <= 7 and week["reaction"]["days"] <= 7
    assert fixture_client.get("/api/market?time_range=24h").status_code == 422


def test_market_overview_for_a_selected_ticker(fixture_client):
    tsla = MarketOverview.model_validate(fixture_client.get("/api/market?symbol=tsla").json())
    assert (tsla.symbol, tsla.name) == ("TSLA", "Tesla")
    assert tsla.reaction.history and tsla.closes
    assert tsla.tickers[0].symbol == "SPY"  # the selector list is the same for every selection
    spy = fixture_client.get("/api/market?symbol=SPY").json()
    assert spy["name"] == "S&P 500"
    missing = fixture_client.get("/api/market?symbol=NOPE")
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "not_found"
