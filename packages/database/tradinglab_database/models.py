from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True), dict[str, Any]: JSON, list[str]: JSON}


class Source(Base):
    __tablename__ = "sources"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(120))
    weight: Mapped[float] = mapped_column(Float, default=1.0)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class SourceState(Base):
    """Cursor and freshness bookkeeping per source; one row per source."""

    __tablename__ = "source_states"

    source_id: Mapped[str] = mapped_column(ForeignKey("sources.id"), primary_key=True)
    cursor: Mapped[str | None] = mapped_column(Text)
    last_attempt_at: Mapped[datetime | None]
    last_success_at: Mapped[datetime | None]
    last_error: Mapped[str | None] = mapped_column(Text)
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0)
    rate_limit_remaining: Mapped[int | None]
    backoff_until: Mapped[datetime | None]


class FetchRun(Base):
    __tablename__ = "fetch_runs"
    __table_args__ = (Index("ix_fetch_runs_source_started", "source_id", "started_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("sources.id"))
    started_at: Mapped[datetime]
    finished_at: Mapped[datetime | None]
    status: Mapped[str] = mapped_column(String(16))
    items_fetched: Mapped[int] = mapped_column(Integer, default=0)
    items_new: Mapped[int] = mapped_column(Integer, default=0)
    items_updated: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)


class ContentItem(Base):
    __tablename__ = "content_items"
    __table_args__ = (
        UniqueConstraint("source_id", "external_id", name="uq_content_source_external"),
        Index("ix_content_published", "published_at"),
        Index("ix_content_url", "url"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("sources.id"))
    external_id: Mapped[str] = mapped_column(String(255))
    url: Mapped[str] = mapped_column(Text)
    author: Mapped[str | None] = mapped_column(String(255))
    title: Mapped[str | None] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(String(8))
    published_at: Mapped[datetime]
    edited_at: Mapped[datetime | None]
    deleted: Mapped[bool] = mapped_column(Boolean, default=False)
    engagement: Mapped[dict[str, Any]] = mapped_column(default=dict)
    raw: Mapped[dict[str, Any]] = mapped_column(default=dict)
    content_hash: Mapped[str] = mapped_column(String(64))
    first_seen_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Entity(Base):
    __tablename__ = "entities"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(16))
    aliases: Mapped[list[str]] = mapped_column(default=list)
    price_symbol: Mapped[str] = mapped_column(String(20))


class EntityMention(Base):
    __tablename__ = "entity_mentions"
    __table_args__ = (
        UniqueConstraint("content_item_id", "entity_id", "analysis_version", name="uq_mention"),
        Index("ix_mention_entity", "entity_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    content_item_id: Mapped[int] = mapped_column(ForeignKey("content_items.id", ondelete="CASCADE"))
    entity_id: Mapped[str] = mapped_column(ForeignKey("entities.id"))
    matched_text: Mapped[str] = mapped_column(String(120))
    span_start: Mapped[int]
    span_end: Mapped[int]
    confidence: Mapped[float]
    analysis_version: Mapped[str] = mapped_column(String(64))


class AnalysisResult(Base):
    __tablename__ = "analysis_results"
    __table_args__ = (UniqueConstraint("content_item_id", "analysis_version", name="uq_analysis"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    content_item_id: Mapped[int] = mapped_column(ForeignKey("content_items.id", ondelete="CASCADE"))
    analysis_version: Mapped[str] = mapped_column(String(64))
    sentiment: Mapped[float]
    sentiment_label: Mapped[int]
    relevance: Mapped[float]
    confidence: Mapped[float]
    topics: Mapped[list[str]] = mapped_column(default=list)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Narrative(Base):
    __tablename__ = "narratives"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text)
    topics: Mapped[list[str]] = mapped_column(default=list)
    entity_ids: Mapped[list[str]] = mapped_column(default=list)
    analysis_version: Mapped[str] = mapped_column(String(64))
    first_seen_at: Mapped[datetime]
    last_seen_at: Mapped[datetime]


class NarrativeItem(Base):
    __tablename__ = "narrative_items"

    narrative_id: Mapped[str] = mapped_column(
        ForeignKey("narratives.id", ondelete="CASCADE"), primary_key=True
    )
    content_item_id: Mapped[int] = mapped_column(
        ForeignKey("content_items.id", ondelete="CASCADE"), primary_key=True
    )


class MetricBucket(Base):
    """Reproducible hourly aggregate per narrative and source kind."""

    __tablename__ = "metric_buckets"
    __table_args__ = (
        UniqueConstraint("narrative_id", "bucket_start", "source_kind", "analysis_version", name="uq_bucket"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    narrative_id: Mapped[str] = mapped_column(ForeignKey("narratives.id", ondelete="CASCADE"))
    bucket_start: Mapped[datetime]
    source_kind: Mapped[str] = mapped_column(String(16))
    volume: Mapped[int]
    weighted_sentiment: Mapped[float] = mapped_column(Float, doc="Sum of sentiment x source weight.")
    weight_total: Mapped[float]
    bullish: Mapped[int]
    neutral: Mapped[int]
    bearish: Mapped[int]
    analysis_version: Mapped[str] = mapped_column(String(64))


class PriceBar(Base):
    __tablename__ = "price_bars"
    __table_args__ = (UniqueConstraint("symbol", "day", name="uq_price_bar"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(20))
    day: Mapped[date] = mapped_column(Date)
    close: Mapped[float]
    provider: Mapped[str] = mapped_column(String(32))


class ResearchSnapshotRow(Base):
    """A saved research snapshot. The payload is the full ``ResearchSnapshot`` contract, so it
    keeps the captured metrics and evidence even after narratives are rebuilt or items expire."""

    __tablename__ = "research_snapshots"
    __table_args__ = (Index("ix_snapshots_created", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime]
    payload: Mapped[dict[str, Any]] = mapped_column()
