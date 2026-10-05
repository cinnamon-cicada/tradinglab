"""Read-side store boundary shared by fixture and database data modes.

Filtering, ranking, pagination, and time roll-ups live here so both stores
return identical shapes for identical inputs.
"""

import base64
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Protocol

from tradinglab_analysis.reaction import summarize
from tradinglab_core.schemas import (
    DataFlag,
    EntityRef,
    EvidenceItem,
    FilterMetadata,
    FilterOption,
    MarketOverview,
    NarrativeDetail,
    NarrativeSummary,
    PricePoint,
    RankMetric,
    SourceHealthItem,
    TimelineBucket,
    TimeRange,
)

RANGE_HOURS = {TimeRange.h24: 24, TimeRange.d7: 24 * 7, TimeRange.d30: 24 * 30}
RANK_LABELS = {
    RankMetric.attention: "Attention",
    RankMetric.velocity: "Velocity",
    RankMetric.sentiment_shift: "Sentiment shift",
    RankMetric.source_diversity: "Source diversity",
    RankMetric.freshness: "Freshness",
}


class NotFoundError(Exception):
    pass


@dataclass(frozen=True)
class SignalQuery:
    time_range: TimeRange = TimeRange.h24
    rank_by: RankMetric = RankMetric.attention
    source: str | None = None
    asset: str | None = None
    language: str | None = None
    min_diversity: int = 0


class ResearchStore(Protocol):
    def now(self) -> datetime: ...
    def narratives(self, query: SignalQuery) -> list[NarrativeDetail]: ...
    def narrative(self, narrative_id: str) -> NarrativeDetail: ...
    def timeline(self, narrative_id: str, start: datetime, end: datetime) -> list[TimelineBucket]: ...
    def evidence(self, narrative_id: str, before: datetime | None) -> list[EvidenceItem]: ...
    def entities(self) -> list[EntityRef]: ...
    def source_health(self) -> list[SourceHealthItem]: ...
    def market(self, start: date, symbol: str | None = None) -> MarketOverview: ...


def encode_cursor(offset: int) -> str:
    return base64.urlsafe_b64encode(json.dumps({"o": offset}).encode()).decode()


def decode_cursor(cursor: str | None) -> int:
    if not cursor:
        return 0
    try:
        return int(json.loads(base64.urlsafe_b64decode(cursor.encode()))["o"])
    except (ValueError, KeyError, TypeError) as exc:
        raise ValueError("Malformed cursor") from exc


def paginate[T](items: Sequence[T], cursor: str | None, limit: int) -> tuple[list[T], str | None]:
    offset = decode_cursor(cursor)
    page = list(items[offset : offset + limit])
    more = offset + limit < len(items)
    return page, encode_cursor(offset + limit) if more else None


def rank_and_filter(items: list[NarrativeDetail], query: SignalQuery) -> list[NarrativeSummary]:
    def keep(n: NarrativeDetail) -> bool:
        if query.asset and query.asset.upper() not in {e.symbol.upper() for e in n.entities}:
            return False
        if query.source and not n.source_mix.get(query.source):
            return False
        return n.metrics.source_diversity >= query.min_diversity

    keys = {
        RankMetric.attention: lambda n: n.metrics.attention,
        RankMetric.velocity: lambda n: n.metrics.velocity,
        RankMetric.sentiment_shift: lambda n: abs(n.metrics.sentiment_shift),
        RankMetric.source_diversity: lambda n: n.metrics.source_diversity,
        RankMetric.freshness: lambda n: n.metrics.last_seen_at.timestamp(),
    }
    ranked = sorted(filter(keep, items), key=keys[query.rank_by], reverse=True)
    return [NarrativeSummary.model_validate(n.model_dump(exclude=_DETAIL_ONLY)) for n in ranked]


_DETAIL_ONLY = set(NarrativeDetail.model_fields) - set(NarrativeSummary.model_fields)


def filter_metadata(items: list[NarrativeDetail]) -> FilterMetadata:
    source_counts: dict[str, int] = {}
    asset_counts: dict[str, int] = {}
    for n in items:
        for kind in n.source_mix:
            source_counts[kind] = source_counts.get(kind, 0) + 1
        for e in n.entities:
            asset_counts[e.symbol] = asset_counts.get(e.symbol, 0) + 1
    labels = {"news": "News", "reddit": "Reddit", "x": "X"}
    return FilterMetadata(
        sources=[
            FilterOption(value=k, label=labels.get(k, k), count=v) for k, v in sorted(source_counts.items())
        ],
        assets=[FilterOption(value=k, label=k, count=v) for k, v in sorted(asset_counts.items())],
        languages=[FilterOption(value="en", label="English")],
        time_ranges=[FilterOption(value=r.value, label=r.value) for r in TimeRange],
        rank_metrics=[FilterOption(value=m.value, label=label) for m, label in RANK_LABELS.items()],
    )


def rollup_daily(buckets: list[TimelineBucket]) -> list[TimelineBucket]:
    days: dict[str, list[TimelineBucket]] = {}
    for b in buckets:
        days.setdefault(b.start.date().isoformat(), []).append(b)
    out = []
    for group in days.values():
        volume = sum(b.volume for b in group)
        weighted = [(b.sentiment, b.volume) for b in group if b.sentiment is not None]
        mix: dict[str, int] = {}
        for b in group:
            for k, v in b.source_mix.items():
                mix[k] = mix.get(k, 0) + v
        start = group[0].start.replace(hour=0, minute=0, second=0, microsecond=0)
        out.append(
            TimelineBucket(
                start=start,
                end=start + timedelta(days=1),
                volume=volume,
                sentiment=round(sum(s * v for s, v in weighted) / volume, 3) if volume else None,
                bullish=sum(b.bullish for b in group),
                neutral=sum(b.neutral for b in group),
                bearish=sum(b.bearish for b in group),
                source_mix=mix,
                price_close=next((b.price_close for b in reversed(group) if b.price_close), None),
            )
        )
    return out


def trim_market(overview: MarketOverview, start: date) -> MarketOverview:
    """Restrict the main chart to days on or after ``start`` and recompute its summary."""
    history = [d for d in overview.reaction.history if d.day >= start]
    return overview.model_copy(
        update={
            "closes": [p for p in overview.closes if p.day >= start],
            "reaction": summarize(overview.symbol, history),
        }
    )


def coverage_flags(
    store: ResearchStore, start: datetime, buckets: list[TimelineBucket], stale_after: timedelta
) -> list[DataFlag]:
    flags = []
    if not buckets or buckets[0].start - start > timedelta(hours=2):
        flags.append(DataFlag.partial)
    if not buckets or store.now() - buckets[-1].end > stale_after:
        flags.append(DataFlag.stale)
    return flags


class FixtureStore:
    """Serves the recorded prototype data set; used for design work and UI tests."""

    def __init__(self, path: Path):
        data = json.loads(path.read_text())
        self._now = datetime.fromisoformat(data["generated_at"])
        self._narratives = [NarrativeDetail.model_validate(n) for n in data["narratives"]]
        self._timelines = {
            k: [TimelineBucket.model_validate(b) for b in v] for k, v in data["timelines"].items()
        }
        self._evidence = {k: [EvidenceItem.model_validate(e) for e in v] for k, v in data["evidence"].items()}
        self._health = [SourceHealthItem.model_validate(h) for h in data["health"]]
        self._market = MarketOverview.model_validate(data["market"])

    def now(self) -> datetime:
        return self._now

    def narratives(self, query: SignalQuery) -> list[NarrativeDetail]:
        return self._narratives

    def narrative(self, narrative_id: str) -> NarrativeDetail:
        for n in self._narratives:
            if n.id == narrative_id:
                return n
        raise NotFoundError(narrative_id)

    def timeline(self, narrative_id: str, start: datetime, end: datetime) -> list[TimelineBucket]:
        self.narrative(narrative_id)
        return [b for b in self._timelines[narrative_id] if start <= b.start < end]

    def evidence(self, narrative_id: str, before: datetime | None) -> list[EvidenceItem]:
        self.narrative(narrative_id)
        return [e for e in self._evidence[narrative_id] if before is None or e.published_at <= before]

    def entities(self) -> list[EntityRef]:
        seen = {e.id: e for n in self._narratives for e in n.entities}
        return sorted(seen.values(), key=lambda e: e.symbol)

    def source_health(self) -> list[SourceHealthItem]:
        return self._health

    def market(self, start: date, symbol: str | None = None) -> MarketOverview:
        if symbol is None or symbol.upper() == self._market.symbol:
            return trim_market(self._market, start)
        ticker = next((t for t in self._market.tickers if t.symbol.upper() == symbol.upper()), None)
        if ticker is None or ticker.narrative_id is None:
            raise NotFoundError(symbol)
        narrative = self.narrative(ticker.narrative_id)
        closes: dict[date, float] = {}
        for bucket in self._timelines[narrative.id]:
            if bucket.price_close is not None:
                closes[bucket.start.date()] = bucket.price_close
        reaction = narrative.reaction
        overview = self._market.model_copy(
            update={
                "symbol": reaction.symbol if reaction else ticker.symbol,
                "name": ticker.name,
                "closes": [PricePoint(day=d, close=c) for d, c in sorted(closes.items())],
                "reaction": reaction or summarize(ticker.symbol, []),
            }
        )
        return trim_market(overview, start)
