"""Offline replay of recorded provider responses.

Lets local development and tests exercise the real adapters without credentials or
network access. Handlers emulate each provider's filtering so cursors behave as they
would live.
"""

import json
from datetime import UTC, datetime
from pathlib import Path

import httpx


def finnhub_handler(fixtures_dir: Path):
    articles = json.loads((fixtures_dir / "finnhub" / "news.json").read_text())

    def handle(request: httpx.Request) -> httpx.Response:
        params = request.url.params
        if request.url.path.endswith("/company-news"):
            start = datetime.fromisoformat(params["from"]).date()
            end = datetime.fromisoformat(params["to"]).date()
            hits = [
                a
                for a in articles
                if params["symbol"] in a["related"].split(",")
                and start <= datetime.fromtimestamp(a["datetime"], UTC).date() <= end
            ]
        else:
            hits = [a for a in articles if a["category"] == params["category"]]
        return httpx.Response(200, json=sorted(hits, key=lambda a: -a["datetime"]))

    return handle


def alphavantage_handler(fixtures_dir: Path):
    body = json.loads((fixtures_dir / "alphavantage" / "news_sentiment.json").read_text())

    def handle(request: httpx.Request) -> httpx.Response:
        start = datetime.strptime(request.url.params["time_from"], "%Y%m%dT%H%M")
        feed = [a for a in body["feed"] if datetime.strptime(a["time_published"], "%Y%m%dT%H%M%S") >= start]
        feed.sort(key=lambda a: a["time_published"])
        return httpx.Response(200, json={**body, "items": str(len(feed)), "feed": feed})

    return handle


# Replayed listings are served in short pages so cursor paging is exercised offline.
REPLAY_PAGE = 3


def reddit_handler(fixtures_dir: Path):
    listings = json.loads((fixtures_dir / "reddit" / "new.json").read_text())

    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/access_token"):
            return httpx.Response(200, json={"access_token": "replay", "expires_in": 3600})
        community = request.url.path.split("/")[2]
        children = listings.get(community, [])
        after = request.url.params.get("after")
        start = next((i + 1 for i, c in enumerate(children) if c["data"]["name"] == after), 0)
        page = children[start : start + min(REPLAY_PAGE, int(request.url.params.get("limit", 25)))]
        more = start + len(page) < len(children)
        body = {
            "kind": "Listing",
            "data": {"after": page[-1]["data"]["name"] if page and more else None, "children": page},
        }
        return httpx.Response(200, json=body, headers={"x-ratelimit-remaining": "99.0"})

    return handle


def x_handler(fixtures_dir: Path):
    timelines = json.loads((fixtures_dir / "x" / "timelines.json").read_text())
    by_id = {t["id"]: t for t in timelines.values()}

    def handle(request: httpx.Request) -> httpx.Response:
        parts = request.url.path.split("/")
        if "by" in parts:
            account = next((t for h, t in timelines.items() if h.lower() == parts[-1].lower()), None)
            if account is None:
                return httpx.Response(200, json={"errors": [{"detail": f"Could not find user {parts[-1]}"}]})
            return httpx.Response(200, json={"data": {"id": account["id"], "username": parts[-1]}})
        params = request.url.params
        posts = by_id[parts[-2]]["posts"]
        if "since_id" in params:
            posts = [p for p in posts if int(p["id"]) > int(params["since_id"])]
        else:
            start = params["start_time"].replace("Z", "+00:00")
            posts = [p for p in posts if p["created_at"].replace("Z", "+00:00") >= start]
        offset = int(params.get("pagination_token", 0))
        page = posts[offset : offset + REPLAY_PAGE]
        meta = {"result_count": len(page)}
        if posts:
            meta["newest_id"] = posts[0]["id"]
        if offset + REPLAY_PAGE < len(posts):
            meta["next_token"] = str(offset + REPLAY_PAGE)
        body = {"data": page, "meta": meta} if page else {"meta": meta}
        return httpx.Response(200, json=body, headers={"x-rate-limit-remaining": "1490"})

    return handle


def replay_client(fixtures_dir: Path, source_key: str) -> httpx.Client:
    handlers = {
        "news:finnhub": finnhub_handler,
        "news:alphavantage": alphavantage_handler,
        "reddit": reddit_handler,
        "x": x_handler,
    }
    handler = handlers.get(source_key) or handlers[source_key.partition(":")[0]]
    return httpx.Client(transport=httpx.MockTransport(handler(fixtures_dir)))
