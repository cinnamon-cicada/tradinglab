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


def replay_client(fixtures_dir: Path, source_key: str) -> httpx.Client:
    handlers = {"news:finnhub": finnhub_handler, "news:alphavantage": alphavantage_handler}
    return httpx.Client(transport=httpx.MockTransport(handlers[source_key](fixtures_dir)))
