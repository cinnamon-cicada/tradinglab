"""Alpha Vantage NEWS_SENTIMENT adapter (fallback news source).

Used when Finnhub is rate limited or unavailable. The free tier allows roughly 25
requests per day, so one request covers everything since the cursor. Alpha Vantage's
own sentiment scores are kept in ``raw`` for comparison and are not used as ours.
"""

from datetime import UTC, datetime, timedelta

import httpx

from tradinglab_connectors.base import (
    PermanentError,
    RateLimitedError,
    canonical_url,
    request_json,
    url_id,
)
from tradinglab_core.schemas import ContentItemIn, FetchPage

API_URL = "https://www.alphavantage.co/query"
LIMIT = 1000
OVERLAP = timedelta(minutes=30)
INITIAL_LOOKBACK = timedelta(days=7)


def parse_time(value: str) -> datetime:
    return datetime.strptime(value, "%Y%m%dT%H%M%S").replace(tzinfo=UTC)


class AlphaVantageAdapter:
    source_key = "news:alphavantage"

    def __init__(self, client: httpx.Client, api_key: str | None, now: datetime | None = None):
        self.client = client
        self.api_key = api_key
        self.now = now

    def fetch(self, cursor: str | None) -> FetchPage:
        if not self.api_key:
            raise PermanentError("TL_ALPHAVANTAGE_API_KEY is not set")
        now = self.now or datetime.now(UTC)
        start = datetime.fromisoformat(cursor) - OVERLAP if cursor else now - INITIAL_LOOKBACK
        params = {
            "function": "NEWS_SENTIMENT",
            "time_from": start.strftime("%Y%m%dT%H%M"),
            "sort": "EARLIEST",
            "limit": LIMIT,
            "apikey": self.api_key,
        }
        body = request_json(self.client, "GET", API_URL, params=params)[0]
        # Alpha Vantage reports quota and key problems in a 200 response body.
        if "Information" in body or "Note" in body:
            message = body.get("Information") or body.get("Note")
            if "rate limit" in message.lower() or "frequency" in message.lower():
                raise RateLimitedError("Alpha Vantage quota exhausted", timedelta(hours=1))
            raise PermanentError(f"Alpha Vantage: {message[:160]}")
        if "Error Message" in body:
            raise PermanentError(f"Alpha Vantage: {body['Error Message'][:160]}")
        feed = body.get("feed") or []
        items = [
            self._to_item(a) for a in feed if a.get("url") and a.get("title") and a.get("time_published")
        ]
        items = [i for i in items if i.published_at <= now]
        newest = max((i.published_at for i in items), default=None)
        next_cursor = newest.isoformat() if newest and len(feed) >= LIMIT else None
        return FetchPage(
            items=items, next_cursor=next_cursor, resume_cursor=newest.isoformat() if newest else cursor
        )

    def _to_item(self, article: dict) -> ContentItemIn:
        url = canonical_url(article["url"])
        title = article["title"].strip()
        return ContentItemIn(
            source_key=self.source_key,
            external_id=url_id(url),
            url=url,
            author=article.get("source") or article.get("source_domain") or None,
            title=title,
            text=(article.get("summary") or "").strip() or title,
            language="en",
            published_at=parse_time(article["time_published"]),
            raw={
                k: article.get(k)
                for k in ("source", "source_domain", "topics", "overall_sentiment_score", "ticker_sentiment")
            },
        )
