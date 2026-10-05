"""Database-backed read store: shapes stored narratives, buckets, and prices into API contracts."""

from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

from tradinglab_analysis.aggregate import RELEVANCE_THRESHOLD
from tradinglab_analysis.reaction import daily_reaction, summarize
from tradinglab_analysis.sentiment import label
from tradinglab_api.store import RANGE_HOURS, NotFoundError, SignalQuery
from tradinglab_core.catalog import ENTITIES_BY_ID
from tradinglab_core.schemas import (
    DataFlag,
    EntityRef,
    EvidenceItem,
    MarketOverview,
    NarrativeDetail,
    NarrativeMetrics,
    PricePoint,
    ReactionSummary,
    SourceHealthItem,
    SourceStatus,
    TickerItem,
    TimelineBucket,
    TimeRange,
)
from tradinglab_core.settings import Settings
from tradinglab_database.models import Entity, MetricBucket, Narrative
from tradinglab_database.repositories import PriceRepository, ReadRepository, SourceRepository
from tradinglab_database.session import session_scope

SPARK_POINTS = 8
MARKET_ENTITY = "spy"
MIN_CONFIDENT_ITEMS = 5
REACTION_DAYS = 30


def hour_floor(ts: datetime) -> datetime:
    return ts.replace(minute=0, second=0, microsecond=0)


def sentiment_of(buckets: list[MetricBucket]) -> float | None:
    weight = sum(b.weight_total for b in buckets)
    return sum(b.weighted_sentiment for b in buckets) / weight if weight else None


def entity_ref(e: Entity) -> EntityRef:
    return EntityRef(id=e.id, symbol=e.symbol, name=e.name, kind=e.kind)


class DatabaseStore:
    def __init__(self, settings: Settings, clock: Callable[[], datetime] | None = None):
        self.url = settings.database_url
        self.stale_after = timedelta(minutes=settings.stale_after_minutes)
        self.clock = clock or (lambda: datetime.now(UTC))

    def now(self) -> datetime:
        return self.clock()

    # --- narratives -------------------------------------------------------------

    def _build(
        self,
        repo: ReadRepository,
        narratives: list[Narrative],
        hours: int,
        unhealthy: bool,
        with_reaction: bool = False,
    ) -> list[NarrativeDetail]:
        now = self.now()
        end = hour_floor(now) + timedelta(hours=1)
        start, prior_start = end - timedelta(hours=hours), end - timedelta(hours=2 * hours)
        by_narrative: dict[str, list[MetricBucket]] = defaultdict(list)
        for b in repo.buckets(prior_start, end):
            by_narrative[b.narrative_id].append(b)
        entities = {e.id: e for e in repo.entities()}
        stats = repo.item_stats(start, end, narratives[0].analysis_version) if narratives else {}
        out = []
        for n in narratives:
            history = repo.buckets(n.first_seen_at - timedelta(hours=1), start, n.id)
            current = [b for b in by_narrative[n.id] if b.bucket_start >= start]
            prior = [b for b in by_narrative[n.id] if b.bucket_start < start]
            attention, prior_attention = sum(b.volume for b in current), sum(b.volume for b in prior)
            if not attention and not with_reaction:
                continue
            sentiment = sentiment_of(current) or 0.0
            prior_sentiment = sentiment_of(prior)
            sources, mean_conf = stats.get(n.id, (0, 0.0))
            confidence = round(mean_conf * min(1.0, attention / MIN_CONFIDENT_ITEMS), 2)
            flags = []
            if confidence < 0.5:
                flags.append(DataFlag.low_confidence)
            if now - n.last_seen_at > self.stale_after:
                flags.append(DataFlag.stale)
            if unhealthy:
                flags.append(DataFlag.partial)
            step = hours / SPARK_POINTS
            spark = [0] * SPARK_POINTS
            mix: dict[str, int] = defaultdict(int)
            for b in current:
                index = int((b.bucket_start - start).total_seconds() // 3600 // step)
                spark[min(SPARK_POINTS - 1, index)] += b.volume
                mix[b.source_kind] += b.volume
            history_hours = max(1.0, (start - hour_floor(n.first_seen_at)).total_seconds() / 3600)
            lead = entities[n.entity_ids[0]]
            out.append(
                NarrativeDetail(
                    id=n.id,
                    title=n.title,
                    topics=n.topics,
                    entities=[entity_ref(entities[e]) for e in n.entity_ids if e in entities],
                    metrics=NarrativeMetrics(
                        attention=attention,
                        velocity=round(attention / prior_attention - 1, 3)
                        if prior_attention
                        else float(attention > 0),
                        sentiment=round(sentiment, 3),
                        sentiment_shift=round(sentiment - prior_sentiment, 3)
                        if prior_sentiment is not None
                        else 0.0,
                        source_diversity=sources,
                        last_seen_at=n.last_seen_at,
                    ),
                    daily_signal=label(sentiment),
                    confidence=confidence,
                    flags=flags,
                    sparkline=spark,
                    source_mix=dict(mix),
                    summary=n.summary,
                    baseline_attention=round(sum(b.volume for b in history) / history_hours, 3),
                    baseline_sentiment=round(sentiment_of(history) or 0.0, 3),
                    analysis_version=n.analysis_version,
                    reaction=self._reaction(repo, n, lead.price_symbol) if with_reaction else None,
                )
            )
        return out

    def _narrative_daily(
        self, repo: ReadRepository, narrative_id: str, start: datetime, end: datetime
    ) -> dict[date, tuple[float, int]]:
        """Weighted mean sentiment and item count per UTC day for one narrative."""
        per_day: dict[date, list[MetricBucket]] = defaultdict(list)
        for b in repo.buckets(start, end, narrative_id):
            per_day[b.bucket_start.date()].append(b)
        return {d: (sentiment_of(bs) or 0.0, sum(b.volume for b in bs)) for d, bs in per_day.items()}

    def _reaction(self, repo: ReadRepository, n: Narrative, symbol: str) -> ReactionSummary:
        end = self.now()
        start = end - timedelta(days=REACTION_DAYS)
        daily = self._narrative_daily(repo, n.id, start, end)
        # One extra week of closes so the first day with sentiment still has a prior close.
        closes = PriceRepository(repo.session).closes(symbol, start.date() - timedelta(days=7), end.date())
        return summarize(symbol, daily_reaction(symbol, daily, closes))

    def _unhealthy(self, session) -> bool:
        health = SourceRepository(session).health(self.now())
        return any(h.enabled and h.status in (SourceStatus.down, SourceStatus.degraded) for h in health)

    def narratives(self, query: SignalQuery) -> list[NarrativeDetail]:
        with session_scope(self.url) as session:
            repo = ReadRepository(session)
            return self._build(
                repo, repo.narratives(), RANGE_HOURS[query.time_range], self._unhealthy(session)
            )

    def narrative(self, narrative_id: str) -> NarrativeDetail:
        with session_scope(self.url) as session:
            repo = ReadRepository(session)
            n = repo.narrative(narrative_id)
            if n is None:
                raise NotFoundError(narrative_id)
            hours = RANGE_HOURS[TimeRange.h24]
            return self._build(repo, [n], hours, self._unhealthy(session), with_reaction=True)[0]

    # --- timeline, evidence, entities, health ---------------------------------------

    def timeline(self, narrative_id: str, start: datetime, end: datetime) -> list[TimelineBucket]:
        with session_scope(self.url) as session:
            repo = ReadRepository(session)
            n = repo.narrative(narrative_id)
            if n is None:
                raise NotFoundError(narrative_id)
            lead = repo.entities([n.entity_ids[0]])[0]
            closes = PriceRepository(session).closes(
                lead.price_symbol, start.date() - timedelta(days=7), end.date()
            )
            hours: dict[datetime, list[MetricBucket]] = defaultdict(list)
            for b in repo.buckets(start, end, narrative_id):
                hours[b.bucket_start].append(b)
        days = sorted(closes)
        out, cursor, close = [], hour_floor(start), None
        while cursor < end:
            while days and days[0] <= cursor.date():
                close = closes[days.pop(0)]
            group = hours.get(cursor, [])
            sentiment = sentiment_of(group)
            out.append(
                TimelineBucket(
                    start=cursor,
                    end=cursor + timedelta(hours=1),
                    volume=sum(b.volume for b in group),
                    sentiment=round(sentiment, 3) if sentiment is not None else None,
                    bullish=sum(b.bullish for b in group),
                    neutral=sum(b.neutral for b in group),
                    bearish=sum(b.bearish for b in group),
                    source_mix={b.source_kind: b.volume for b in group},
                    price_close=close,
                )
            )
            cursor += timedelta(hours=1)
        return out

    def evidence(self, narrative_id: str, before: datetime | None) -> list[EvidenceItem]:
        with session_scope(self.url) as session:
            repo = ReadRepository(session)
            n = repo.narrative(narrative_id)
            if n is None:
                raise NotFoundError(narrative_id)
            return [
                EvidenceItem(
                    id=str(item.id),
                    source_kind=source.kind,
                    source_name=source.name,
                    url=item.url,
                    author=item.author,
                    title=item.title,
                    excerpt=item.text[:500],
                    published_at=item.published_at,
                    sentiment=result.sentiment,
                    confidence=result.confidence,
                    entities=symbols,
                    analysis_version=result.analysis_version,
                )
                for item, result, source, symbols in repo.evidence(narrative_id, before, n.analysis_version)
            ]

    def entities(self) -> list[EntityRef]:
        with session_scope(self.url) as session:
            return [entity_ref(e) for e in ReadRepository(session).entities()]

    def market(self, start: date, symbol: str | None = None) -> MarketOverview:
        """Market-wide sentiment vs. the benchmark, or one asset's narrative vs. its own price."""
        benchmark = ENTITIES_BY_ID[MARKET_ENTITY]
        now = self.now()
        since = datetime.combine(start, datetime.min.time(), UTC)
        with session_scope(self.url) as session:
            repo = ReadRepository(session)
            prices = PriceRepository(session)
            narratives = repo.narratives()
            entities = [e for e in repo.entities() if e.kind != "macro"]
            unhealthy = self._unhealthy(session)
            flags = [DataFlag.partial] if unhealthy else []
            if narratives and now - max(n.last_seen_at for n in narratives) > self.stale_after:
                flags.append(DataFlag.stale)

            subject = None
            if symbol and symbol.upper() != benchmark.symbol:
                subject = next((e for e in entities if e.symbol.upper() == symbol.upper()), None)
                if subject is None:
                    raise NotFoundError(symbol)
            if subject is None:
                price_symbol, name = benchmark.market_symbol, benchmark.name
                version = narratives[0].analysis_version if narratives else None
                daily = repo.daily_sentiment(since, now, version, RELEVANCE_THRESHOLD) if version else {}
            else:
                price_symbol, name = subject.price_symbol, subject.name
                has_narrative = repo.narrative(subject.id) is not None
                daily = self._narrative_daily(repo, subject.id, since, now) if has_narrative else {}
            # One extra week of closes so the first day with sentiment still has a prior close.
            closes = prices.closes(price_symbol, start - timedelta(days=7), now.date())
            history = daily_reaction(price_symbol, daily, closes) if daily else []

            current = {n.id: n for n in self._build(repo, narratives, 24, unhealthy)}
            tickers = []
            # The benchmark leads the list; it is the default selection.
            for entity in sorted(entities, key=lambda e: (e.id != MARKET_ENTITY, e.symbol)):
                recent = prices.closes(entity.price_symbol, now.date() - timedelta(days=14), now.date())
                days = sorted(recent)
                narrative = current.get(entity.id)
                tickers.append(
                    TickerItem(
                        symbol=entity.symbol,
                        name=entity.name,
                        narrative_id=narrative.id if narrative else None,
                        close=recent[days[-1]] if days else None,
                        change=round(recent[days[-1]] / recent[days[-2]] - 1, 4) if len(days) > 1 else None,
                        sentiment=narrative.metrics.sentiment if narrative else None,
                        signal=narrative.daily_signal if narrative else None,
                    )
                )
        return MarketOverview(
            generated_at=now,
            symbol=price_symbol,
            name=name,
            closes=[PricePoint(day=d, close=c) for d, c in sorted(closes.items()) if d >= start],
            reaction=summarize(price_symbol, history),
            tickers=tickers,
            flags=flags,
        )

    def source_health(self) -> list[SourceHealthItem]:
        with session_scope(self.url) as session:
            return SourceRepository(session).health(self.now())
