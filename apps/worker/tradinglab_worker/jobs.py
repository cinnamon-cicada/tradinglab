"""Worker jobs. Each is idempotent and safe to re-run or run concurrently per source."""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from tradinglab_analysis.aggregate import build_narratives
from tradinglab_analysis.pipeline import analysis_version, analyze
from tradinglab_analysis.sentiment import SentimentScorer, build_scorer
from tradinglab_connectors.base import (
    PermanentError,
    RateLimitedError,
    RetryPolicy,
    SourceAdapter,
    SourceError,
    with_retries,
)
from tradinglab_connectors.prices import FixturePriceProvider, PriceProvider, YFinanceProvider
from tradinglab_connectors.registry import build_adapter
from tradinglab_core.catalog import ENTITIES, SOURCES
from tradinglab_core.schemas import SourceKind
from tradinglab_core.settings import Settings, get_settings
from tradinglab_database.repositories import (
    AnalysisRepository,
    CatalogRepository,
    ContentRepository,
    NarrativeRepository,
    PriceRepository,
    SourceRepository,
)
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


def set_sources_enabled(prefix: str, enabled: bool, settings: Settings | None = None) -> list[str]:
    """Enable or disable every catalog source whose key is ``prefix`` or starts with ``prefix:``."""
    settings = settings or get_settings()
    keys = [s.key for s in SOURCES if s.key == prefix or s.key.startswith(f"{prefix.rstrip(':')}:")]
    with session_scope(settings.database_url) as session:
        catalog = CatalogRepository(session)
        catalog.sync()
        for key in keys:
            catalog.set_enabled(key, enabled)
    return keys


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
        remaining = None
        try:
            for _ in range(settings.max_pages_per_run):
                page = with_retries(lambda c=cursor: adapter.fetch(c), policy)
                new, updated = content.upsert(source_key, page.items)
                report.pages += 1
                report.fetched += len(page.items)
                report.new += new
                report.updated += updated
                cursor = page.resume_cursor or cursor
                remaining = page.rate_limit_remaining if page.rate_limit_remaining is not None else remaining
                run.items_fetched, run.items_new, run.items_updated = (
                    report.fetched,
                    report.new,
                    report.updated,
                )
                state.cursor = cursor
                session.commit()
                if not page.next_cursor:
                    break
            sources.finish_run(run, now, cursor, rate_limit_remaining=remaining)
        except SourceError as exc:
            report.status = "rate_limited" if isinstance(exc, RateLimitedError) else "error"
            report.error = str(exc)
            log.warning("ingest %s failed: %s", source_key, exc)
            sources.finish_run(
                run,
                now,
                cursor,
                error=str(exc),
                rate_limit_remaining=0 if isinstance(exc, RateLimitedError) else remaining,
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


SOCIAL_KINDS = (SourceKind.reddit, SourceKind.x)


def ingest_social(
    settings: Settings | None = None,
    adapters: dict[str, SourceAdapter] | None = None,
    now: datetime | None = None,
    policy: RetryPolicy = DEFAULT_RETRY,
) -> list[IngestReport]:
    """Ingest every Reddit community and X account as an independent source.

    One source failing never stops the others. A provider's rate limit is shared by all
    of its sources, so once one is throttled the rest of that provider are deferred to
    the next run instead of each burning a request on the same 429.
    """
    adapters = adapters or {}
    reports: list[IngestReport] = []
    throttled: set[SourceKind] = set()
    for source in SOURCES:
        if source.kind not in SOCIAL_KINDS:
            continue
        if source.kind in throttled:
            reports.append(IngestReport(source.key, status="deferred"))
            continue
        report = ingest_source(source.key, settings, adapters.get(source.key), now, policy)
        if report.status == "rate_limited":
            throttled.add(source.kind)
        reports.append(report)
    return reports


def analysis_text(item) -> str:
    """Headline plus body/summary when the provider supplies one."""
    if item.title and item.text and item.text != item.title:
        return f"{item.title}. {item.text}"
    return item.title or item.text


def analyze_pending(
    settings: Settings | None = None, scorer: SentimentScorer | None = None, batch_size: int = 200
) -> int:
    """Analyse every item lacking a result for the current analysis version."""
    settings = settings or get_settings()
    scorer = scorer or build_scorer(settings.sentiment_backend, settings.claude_cli_model)
    version = analysis_version(scorer)
    total = 0
    while True:
        with session_scope(settings.database_url) as session:
            repo = AnalysisRepository(session)
            items = repo.pending(version, batch_size)
            if not items:
                return total
            results = analyze([analysis_text(i) for i in items], scorer)
            for item, result in zip(items, results, strict=True):
                repo.save(item.id, version, result)
            total += len(items)


def aggregate(
    settings: Settings | None = None,
    scorer: SentimentScorer | None = None,
    now: datetime | None = None,
    window: timedelta = timedelta(days=30),
) -> int:
    settings = settings or get_settings()
    scorer = scorer or build_scorer(settings.sentiment_backend, settings.claude_cli_model)
    version = analysis_version(scorer)
    now = now or datetime.now(UTC)
    with session_scope(settings.database_url) as session:
        rows = AnalysisRepository(session).analyzed_rows(version, now - window)
        builds = build_narratives(rows, now)
        NarrativeRepository(session).replace_all(builds, version)
    return len(builds)


def fetch_prices(
    settings: Settings | None = None,
    provider: PriceProvider | None = None,
    now: datetime | None = None,
    window: timedelta = timedelta(days=45),
) -> dict[str, str]:
    """Store daily closes for every catalog market symbol; fall back to fixtures if allowed."""
    settings = settings or get_settings()
    provider = provider or YFinanceProvider()
    fallback = FixturePriceProvider(settings.fixtures_dir) if settings.price_fixture_fallback else None
    end = (now or datetime.now(UTC)).date()
    start = end - window
    used: dict[str, str] = {}
    with session_scope(settings.database_url) as session:
        repo = PriceRepository(session)
        for symbol in sorted({e.market_symbol for e in ENTITIES}):
            try:
                closes, source = provider.daily_closes(symbol, start, end), provider.name
            except SourceError as exc:
                if fallback is None:
                    raise
                log.warning("price provider failed for %s (%s); using fixtures", symbol, exc)
                closes, source = fallback.daily_closes(symbol, start, end), fallback.name
            repo.upsert(symbol, closes, source)
            used[symbol] = source
    return used
