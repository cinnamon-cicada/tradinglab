"""Offline replay of recorded provider responses.

Lets local development and tests exercise the real adapters without
credentials or network access. Each handler emulates the provider's
filtering so cursors behave as they would live.
"""

import json
from datetime import UTC, datetime
from pathlib import Path

import httpx


def gdelt_handler(fixtures_dir: Path):
    articles = json.loads((fixtures_dir / "gdelt" / "artlist.json").read_text())["articles"]

    def handle(request: httpx.Request) -> httpx.Response:
        params = request.url.params
        start = datetime.strptime(params["startdatetime"], "%Y%m%d%H%M%S").replace(tzinfo=UTC)
        end = datetime.strptime(params["enddatetime"], "%Y%m%d%H%M%S").replace(tzinfo=UTC)
        limit = int(params.get("maxrecords", 250))

        def seen(a: dict) -> datetime:
            return datetime.strptime(a["seendate"], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)

        window = sorted((a for a in articles if start <= seen(a) <= end), key=seen)
        return httpx.Response(200, json={"articles": window[:limit]})

    return handle


def replay_client(fixtures_dir: Path) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(gdelt_handler(fixtures_dir)))
