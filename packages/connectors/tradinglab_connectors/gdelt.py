"""GDELT DOC 2.0 article-list adapter.

GDELT exposes article metadata (URL, title, domain, language, seen time), not
article bodies, so only headline-level text is stored. The cursor is the
``seendate`` of the newest item processed; pages are requested oldest-first so
a capped page can be resumed without gaps.
"""

import hashlib
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx

from tradinglab_connectors.base import RateLimitedError, TransientError, get_json
from tradinglab_core.catalog import ENTITIES
from tradinglab_core.schemas import ContentItemIn, FetchPage

API_URL = "https://api.gdeltproject.org/api/v2/doc/doc"
MAX_RECORDS = 250
# Re-read a short overlap so late-indexed articles are not skipped; dedup makes it idempotent.
OVERLAP = timedelta(minutes=15)
INITIAL_LOOKBACK = timedelta(days=7)
TRACKING_PREFIXES = ("utm_", "fbclid", "gclid", "mc_", "cmpid", "ocid")
LANGUAGES = {
    "English": "en",
    "Spanish": "es",
    "German": "de",
    "French": "fr",
    "Japanese": "ja",
    "Chinese": "zh",
}


def canonical_url(url: str) -> str:
    parts = urlsplit(url.strip())
    query = [(k, v) for k, v in parse_qsl(parts.query) if not k.lower().startswith(TRACKING_PREFIXES)]
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower() or "https", parts.netloc.lower(), path, urlencode(query), ""))


def build_query() -> str:
    """One OR-query over each curated entity's primary alias (GDELT caps query length)."""
    names = sorted({e.aliases[0] for e in ENTITIES})
    return "(" + " OR ".join(f'"{n}"' if " " in n else n for n in names) + ") sourcelang:english"


def parse_seendate(value: str) -> datetime:
    return datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)


class GdeltAdapter:
    source_key = "news:gdelt"

    def __init__(self, client: httpx.Client, now: datetime | None = None, query: str | None = None):
        self.client = client
        self.now = now
        self.query = query or build_query()

    def fetch(self, cursor: str | None) -> FetchPage:
        now = self.now or datetime.now(UTC)
        start = datetime.fromisoformat(cursor) - OVERLAP if cursor else now - INITIAL_LOOKBACK
        params = {
            "query": self.query,
            "mode": "artlist",
            "format": "json",
            "sort": "dateasc",
            "maxrecords": MAX_RECORDS,
            "startdatetime": start.strftime("%Y%m%d%H%M%S"),
            "enddatetime": now.strftime("%Y%m%d%H%M%S"),
        }
        try:
            body = get_json(self.client, API_URL, params)
        except TransientError as exc:
            if "limit requests" in str(exc).lower():
                raise RateLimitedError("GDELT throttled the request", timedelta(seconds=5)) from exc
            raise
        articles = body.get("articles") or []
        items = [self._to_item(a) for a in articles if a.get("url") and a.get("title") and a.get("seendate")]
        newest = max((i.published_at for i in items), default=None)
        # A full page means more may follow; an empty or short page means we are caught up.
        next_cursor = newest.isoformat() if newest and len(articles) >= MAX_RECORDS else None
        page_cursor = newest.isoformat() if newest else cursor
        return FetchPage(items=items, next_cursor=next_cursor, resume_cursor=page_cursor)

    def _to_item(self, article: dict) -> ContentItemIn:
        url = canonical_url(article["url"])
        return ContentItemIn(
            source_key=self.source_key,
            external_id=hashlib.sha1(url.encode()).hexdigest(),
            url=url,
            author=article.get("domain"),
            title=article["title"].strip(),
            text=article["title"].strip(),
            language=LANGUAGES.get(article.get("language", "")),
            published_at=parse_seendate(article["seendate"]),
            raw={k: article.get(k) for k in ("url", "domain", "language", "sourcecountry", "seendate")},
        )
