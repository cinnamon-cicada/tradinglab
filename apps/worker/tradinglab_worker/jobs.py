"""Worker jobs. Each is idempotent and safe to re-run or run concurrently per source."""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from tradinglab_connectors.base import (
    PermanentError,
    RateLimitedError,
    RetryPolicy,
    SourceAdapter,
    SourceError,
    with_retries,
)
from tradinglab_connectors.registry import build_adapter
from tradinglab_core.settings import Settings, get_settings
from tradinglab_database.repositories import CatalogRepository, ContentRepository, SourceRepository
from tradinglab_database.session import session_scope

log = logging.getLogger(__name__)
DEFAULT_RETRY = RetryPolicy()


@dataclass
class IngestReport:
    source_key: str
    status: str
    fetched: int = 0
    new: int = 0
    updated: int = 0
    pages: int = 0
    error: str | None = None


def bootstrap(settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    with session_scope(settings.database_url) as session:
        CatalogRepository(session).sync()


def backoff_for(failures: int, error: SourceError) -> timedelta:
    if isinstance(error, RateLimitedError) and error.retry_after:
        return error.retry_after
    if isinstance(error, PermanentError):
        return timedelta(hours=6)
    return timedelta(minutes=min(60, 2**failures))


def ingest_source(
    source_key: str,
    settings: Settings | None = None,
    adapter: SourceAdapter | None = None,
    now: datetime | None = None,
    policy: RetryPolicy = DEFAULT_RETRY,
) -> IngestReport:
    settings = settings or get_settings()
    now = now or datetime.now(UTC)
    report = IngestReport(source_key, status="ok")
    with session_scope(settings.database_url) as session:
        sources = SourceRepository(session)
        if not sources.get(source_key).enabled:
            return IngestReport(source_key, status="disabled")
        state = sources.state(source_key)
        if state.backoff_until and state.backoff_until > now:
            return IngestReport(source_key, status="backing_off")
        adapter = adapter or build_adapter(source_key, settings)
        content = ContentRepository(session)
        run = sources.start_run(source_key, now)
        session.commit()
        cursor = state.cursor
        try:
            for _ in range(settings.max_pages_per_run):
                page = with_retries(lambda c=cursor: adapter.fetch(c), policy)
                new, updated = content.upsert(source_key, page.items)
                report.pages += 1
                report.fetched += len(page.items)
                report.new += new
                report.updated += updated
                cursor = page.resume_cursor or cursor
                run.items_fetched, run.items_new, run.items_updated = (
                    report.fetched,
                    report.new,
                    report.updated,
                )
                state.cursor = cursor
                session.commit()
                if not page.next_cursor:
                    break
            sources.finish_run(run, now, cursor)
        except SourceError as exc:
            report.status = "rate_limited" if isinstance(exc, RateLimitedError) else "error"
            report.error = str(exc)
            log.warning("ingest %s failed: %s", source_key, exc)
            sources.finish_run(
                run,
                now,
                cursor,
                error=str(exc),
                backoff=backoff_for(state.consecutive_failures + 1, exc),
            )
    return report


NEWS_PRIMARY = "news:finnhub"
NEWS_FALLBACK = "news:alphavantage"


def ingest_news(
    settings: Settings | None = None,
    adapters: dict[str, SourceAdapter] | None = None,
    now: datetime | None = None,
    policy: RetryPolicy = DEFAULT_RETRY,
) -> list[IngestReport]:
    """Ingest Finnhub; when it is rate limited, backing off, or failing, use Alpha Vantage instead."""
    adapters = adapters or {}
    primary = ingest_source(NEWS_PRIMARY, settings, adapters.get(NEWS_PRIMARY), now, policy)
    if primary.status == "ok":
        return [primary]
    log.info("falling back to %s: %s is %s", NEWS_FALLBACK, NEWS_PRIMARY, primary.status)
    return [primary, ingest_source(NEWS_FALLBACK, settings, adapters.get(NEWS_FALLBACK), now, policy)]
