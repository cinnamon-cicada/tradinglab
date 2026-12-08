"""Finnhub news adapter (primary news source).

One sweep requests company news for every curated US equity plus the general and
crypto market-news feeds. Each request is one page, so a sweep interrupted by the
rate limit resumes at the request where it stopped. Finnhub returns a headline and a
summary paragraph per article.
"""

import json
from datetime import UTC, datetime, timedelta

import httpx

from tradinglab_connectors.base import PermanentError, canonical_url, request_json, url_id
from tradinglab_core.catalog import ENTITIES
from tradinglab_core.schemas import ContentItemIn, FetchPage

API_URL = "https://finnhub.io/api/v1"
CATEGORIES = ("general", "crypto")
# Company news is filtered by calendar day, so re-read a short overlap; dedup keeps it idempotent.
OVERLAP = timedelta(hours=1)
INITIAL_LOOKBACK = timedelta(days=7)


def requests_in_sweep() -> list[tuple[str, str]]:
    symbols = sorted({e.symbol for e in ENTITIES if e.kind == "equity"})
    return [("company", s) for s in symbols] + [("category", c) for c in CATEGORIES]


class FinnhubAdapter:
    source_key = "news:finnhub"

    def __init__(self, client: httpx.Client, api_key: str | None, now: datetime | None = None):
        self.client = client
        self.api_key = api_key
        self.now = now
        self.sweep = requests_in_sweep()

    def fetch(self, cursor: str | None) -> FetchPage:
        if not self.api_key:
            raise PermanentError("TL_FINNHUB_API_KEY is not set")
        now = self.now or datetime.now(UTC)
        state = json.loads(cursor) if cursor else {}
        since = datetime.fromisoformat(state["since"]) if "since" in state else now - INITIAL_LOOKBACK
        index = state.get("i", 0)
        newest = datetime.fromisoformat(state["newest"]) if state.get("newest") else since

        kind, value = self.sweep[index]
        if kind == "company":
            params = {
                "symbol": value,
                "from": (since - OVERLAP).date().isoformat(),
                "to": now.date().isoformat(),
            }
            body = request_json(self.client, "GET", f"{API_URL}/company-news", params=params)[0]
        else:
            body = request_json(self.client, "GET", f"{API_URL}/news", params={"category": value})[0]
        if not isinstance(body, list):
            raise PermanentError(f"unexpected Finnhub payload: {str(body)[:120]}")
        floor = since - OVERLAP
        items = [self._to_item(a) for a in body if a.get("url") and a.get("headline") and a.get("datetime")]
        items = [i for i in items if floor <= i.published_at <= now]
        newest = max([newest, *(i.published_at for i in items)])

        if index + 1 < len(self.sweep):
            following = json.dumps({"since": since.isoformat(), "i": index + 1, "newest": newest.isoformat()})
            return FetchPage(items=items, next_cursor=following, resume_cursor=following)
        # Sweep complete: the next sweep starts from the newest article seen.
        return FetchPage(items=items, resume_cursor=json.dumps({"since": newest.isoformat(), "i": 0}))

    def _to_item(self, article: dict) -> ContentItemIn:
        url = canonical_url(article["url"])
        headline = article["headline"].strip()
        return ContentItemIn(
            source_key=self.source_key,
            external_id=url_id(url),
            url=url,
            author=article.get("source") or None,
            title=headline,
            text=(article.get("summary") or "").strip() or headline,
            language="en",
            published_at=datetime.fromtimestamp(int(article["datetime"]), UTC),
            raw={k: article.get(k) for k in ("id", "category", "related", "source", "url")},
        )
