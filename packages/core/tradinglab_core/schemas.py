"""Pydantic contracts shared by the API, worker, and pipeline.

Provider payload shapes never cross this boundary: adapters translate into
``ContentItemIn`` and the API only exposes the response models below.
"""

from datetime import date
from enum import StrEnum
from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, Field, HttpUrl


class SourceKind(StrEnum):
    reddit = "reddit"
    x = "x"
    news = "news"


class SourceStatus(StrEnum):
    ok = "ok"
    degraded = "degraded"
    down = "down"
    disabled = "disabled"
    idle = "idle"  # enabled but never attempted, e.g. a fallback that has not been needed


class DataFlag(StrEnum):
    stale = "stale"
    partial = "partial"
    low_confidence = "low_confidence"


class RankMetric(StrEnum):
    attention = "attention"
    velocity = "velocity"
    sentiment_shift = "sentiment_shift"
    source_diversity = "source_diversity"
    freshness = "freshness"


# --- Ingestion records -------------------------------------------------------


class ContentItemIn(BaseModel):
    """What every source adapter produces, whatever the provider."""

    source_key: str
    external_id: str
    url: HttpUrl
    author: str | None = None
    title: str | None = None
    text: str
    language: str | None = None
    published_at: AwareDatetime
    edited_at: AwareDatetime | None = None
    deleted: bool = False
    engagement: dict[str, int] = Field(default_factory=dict)
    raw: dict[str, Any] = Field(default_factory=dict)


class FetchPage(BaseModel):
    items: list[ContentItemIn]
    # Set when another page is immediately available.
    next_cursor: str | None = None
    # Where the next scheduled run should resume once this page is stored.
    resume_cursor: str | None = None
    # Requests left in the provider's rate-limit window, when it reports one.
    rate_limit_remaining: int | None = None


# --- API contracts -------------------------------------------------------------


class ErrorBody(BaseModel):
    code: str
    message: str
    details: dict[str, Any] | None = None


class ErrorEnvelope(BaseModel):
    error: ErrorBody


class EntityRef(BaseModel):
    id: str
    symbol: str
    name: str
    kind: Literal["equity", "etf", "crypto", "index", "macro"]


class NarrativeMetrics(BaseModel):
    attention: int = Field(description="Content items in the selected window.")
    velocity: float = Field(description="Change in attention vs. the prior window, as a ratio.")
    sentiment: float = Field(ge=-1, le=1, description="Weighted mean sentiment.")
    sentiment_shift: float = Field(description="Change in sentiment vs. the prior window.")
    source_diversity: int = Field(description="Distinct sources contributing.")
    last_seen_at: AwareDatetime


class NarrativeSummary(BaseModel):
    id: str
    title: str
    topics: list[str]
    entities: list[EntityRef]
    metrics: NarrativeMetrics
    daily_signal: int = Field(ge=-1, le=1, description="Bearish (-1), neutral (0), bullish (1).")
    confidence: float = Field(ge=0, le=1)
    flags: list[DataFlag]
    sparkline: list[int] = Field(description="Attention per bucket, oldest first.")
    source_mix: dict[str, int]


class FilterOption(BaseModel):
    value: str
    label: str
    count: int | None = None


class FilterMetadata(BaseModel):
    sources: list[FilterOption]
    assets: list[FilterOption]
    languages: list[FilterOption]
    time_ranges: list[FilterOption]
    rank_metrics: list[FilterOption]


class SignalsResponse(BaseModel):
    generated_at: AwareDatetime
    window_start: AwareDatetime
    window_end: AwareDatetime
    rank_by: RankMetric
    items: list[NarrativeSummary]
    filters: FilterMetadata
    flags: list[DataFlag]
    next_cursor: str | None = None


class ReactionDay(BaseModel):
    """One day of the text-sentiment vs. stock-motion comparison."""

    day: date
    symbol: str
    sentiment_signal: int = Field(ge=-1, le=1)
    sentiment_score: float
    items: int
    source_mix: dict[str, int] = Field(
        default_factory=dict, description="Items per source kind behind the day's score."
    )
    price_return: float | None = Field(description="Close-to-close return for the day.")
    agreement: bool | None = Field(
        description="True when a non-neutral signal matched the direction of the move."
    )


class ReactionSummary(BaseModel):
    symbol: str
    days: int
    directional_days: int
    hit_rate: float | None
    correlation: float | None
    history: list[ReactionDay]


class PricePoint(BaseModel):
    day: date
    close: float


class TickerItem(BaseModel):
    symbol: str
    name: str
    narrative_id: str | None = Field(description="Narrative to open, when the asset has one in the last 24h.")
    close: float | None
    change: float | None = Field(description="Latest close-to-close return.")
    sentiment: float | None = Field(description="Narrative sentiment over the last 24h.")
    signal: int | None = Field(ge=-1, le=1)


class MarketOverview(BaseModel):
    """Main chart: market-wide daily sentiment against the benchmark index, plus the ticker tape."""

    generated_at: AwareDatetime
    symbol: str
    name: str
    closes: list[PricePoint]
    reaction: ReactionSummary
    tickers: list[TickerItem]
    flags: list[DataFlag]


class NarrativeDetail(NarrativeSummary):
    summary: str
    baseline_attention: float = Field(description="Mean attention per bucket over the baseline.")
    baseline_sentiment: float
    analysis_version: str
    reaction: ReactionSummary | None


class TimelineBucket(BaseModel):
    start: AwareDatetime
    end: AwareDatetime
    volume: int
    sentiment: float | None
    bullish: int
    neutral: int
    bearish: int
    source_mix: dict[str, int]
    price_close: float | None = None


class TimelineResponse(BaseModel):
    narrative_id: str
    bucket: Literal["hour", "day"]
    buckets: list[TimelineBucket]
    flags: list[DataFlag]


class EvidenceItem(BaseModel):
    id: str
    source_kind: SourceKind
    source_name: str
    url: HttpUrl
    author: str | None
    title: str | None
    excerpt: str
    published_at: AwareDatetime
    sentiment: float
    confidence: float
    entities: list[str]
    analysis_version: str


class EvidenceResponse(BaseModel):
    narrative_id: str
    items: list[EvidenceItem]
    next_cursor: str | None = None


class EntitySearchResponse(BaseModel):
    items: list[EntityRef]


class SourceHealthItem(BaseModel):
    id: str
    kind: SourceKind
    name: str
    status: SourceStatus
    enabled: bool
    last_success_at: AwareDatetime | None
    last_attempt_at: AwareDatetime | None
    lag_minutes: int | None
    error_count_24h: int
    last_error: str | None
    rate_limit_remaining: int | None
    items_24h: int


class SourceHealthResponse(BaseModel):
    generated_at: AwareDatetime
    items: list[SourceHealthItem]


# --- Research notebook ----------------------------------------------------------


class SnapshotCreate(BaseModel):
    """What the reader saves; the server captures the metrics and evidence behind it."""

    title: str = Field(min_length=1, max_length=200)
    narrative_ids: list[str] = Field(min_length=1, max_length=4)
    thesis: str = Field("", max_length=4000)
    invalidation: str = Field("", max_length=4000, description="What would prove the thesis wrong.")
    notes: str = Field("", max_length=20000)
    filters: dict[str, str] = Field(default_factory=dict, description="View state when saved.")


class SnapshotUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=200)
    thesis: str | None = Field(None, max_length=4000)
    invalidation: str | None = Field(None, max_length=4000)
    notes: str | None = Field(None, max_length=20000)


class SnapshotSummary(BaseModel):
    id: str
    title: str
    thesis: str
    created_at: AwareDatetime
    updated_at: AwareDatetime
    narrative_ids: list[str]
    symbols: list[str]


class ResearchSnapshot(SnapshotSummary):
    """A saved hypothesis with the narratives and evidence exactly as they stood when saved."""

    invalidation: str
    notes: str
    filters: dict[str, str]
    narratives: list[NarrativeDetail]
    evidence: dict[str, list[EvidenceItem]] = Field(description="Top evidence per narrative id at capture.")


class SnapshotListResponse(BaseModel):
    items: list[SnapshotSummary]


class TimeRange(StrEnum):
    h24 = "24h"
    d7 = "7d"
    d30 = "30d"
