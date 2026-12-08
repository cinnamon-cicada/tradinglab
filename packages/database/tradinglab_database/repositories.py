"""Repository boundaries: the only modules that issue SQL against the schema."""

import hashlib
from datetime import date, datetime, timedelta

from sqlalchemy import case, delete, func, literal_column, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from tradinglab_analysis.aggregate import AnalyzedRow, NarrativeBuild
from tradinglab_analysis.pipeline import ItemAnalysis
from tradinglab_core.catalog import ENTITIES, SOURCES
from tradinglab_core.schemas import (
    ContentItemIn,
    ResearchSnapshot,
    SourceHealthItem,
    SourceKind,
    SourceStatus,
)
from tradinglab_database.models import (
    AnalysisResult,
    ContentItem,
    Entity,
    EntityMention,
    FetchRun,
    MetricBucket,
    Narrative,
    NarrativeItem,
    PriceBar,
    ResearchSnapshotRow,
    Source,
    SourceState,
)


def content_hash(item: ContentItemIn) -> str:
    material = "\x1f".join([item.title or "", item.text, str(item.deleted), str(item.edited_at)])
    return hashlib.sha256(material.encode()).hexdigest()


class CatalogRepository:
    def __init__(self, session: Session):
        self.session = session

    def sync(self) -> None:
        """Upsert the curated catalog. Operator changes to `enabled`/`weight` are preserved.

        Sources dropped from the catalog are disabled, not deleted, so their items stay traceable.
        """
        keys = [s.key for s in SOURCES]
        self.session.execute(update(Source).where(Source.id.not_in(keys)).values(enabled=False))
        for s in SOURCES:
            stmt = insert(Source).values(
                id=s.key, kind=s.kind.value, name=s.name, weight=s.weight, enabled=s.enabled
            )
            self.session.execute(
                stmt.on_conflict_do_update(index_elements=[Source.id], set_={"name": s.name})
            )
        for e in ENTITIES:
            values = dict(
                symbol=e.symbol,
                name=e.name,
                kind=e.kind,
                aliases=list(e.aliases),
                price_symbol=e.market_symbol,
            )
            stmt = insert(Entity).values(id=e.id, **values)
            self.session.execute(stmt.on_conflict_do_update(index_elements=[Entity.id], set_=values))

    def set_enabled(self, source_id: str, enabled: bool) -> None:
        self.session.get_one(Source, source_id).enabled = enabled


class SourceRepository:
    def __init__(self, session: Session):
        self.session = session

    def get(self, source_id: str) -> Source:
        return self.session.get_one(Source, source_id)

    def state(self, source_id: str) -> SourceState:
        state = self.session.get(SourceState, source_id)
        if state is None:
            state = SourceState(source_id=source_id, consecutive_failures=0)
            self.session.add(state)
            self.session.flush()
        return state

    def start_run(self, source_id: str, now: datetime) -> FetchRun:
        run = FetchRun(source_id=source_id, started_at=now, status="running")
        self.session.add(run)
        self.state(source_id).last_attempt_at = now
        self.session.flush()
        return run

    def finish_run(
        self,
        run: FetchRun,
        now: datetime,
        cursor: str | None,
        error: str | None = None,
        rate_limit_remaining: int | None = None,
        backoff: timedelta | None = None,
    ) -> None:
        state = self.state(run.source_id)
        run.finished_at = now
        run.status = "error" if error else "ok"
        run.error = error
        state.cursor = cursor
        state.rate_limit_remaining = rate_limit_remaining
        if error:
            state.last_error = error
            state.consecutive_failures += 1
            state.backoff_until = now + backoff if backoff else None
        else:
            state.last_success_at = now
            state.consecutive_failures = 0
            state.backoff_until = None

    def health(self, now: datetime) -> list[SourceHealthItem]:
        since = now - timedelta(hours=24)
        errors = dict(
            self.session.execute(
                select(FetchRun.source_id, func.count())
                .where(FetchRun.started_at >= since, FetchRun.status == "error")
                .group_by(FetchRun.source_id)
            ).all()
        )
        items = dict(
            self.session.execute(
                select(ContentItem.source_id, func.count())
                .where(ContentItem.first_seen_at >= since)
                .group_by(ContentItem.source_id)
            ).all()
        )
        rows = self.session.execute(
            select(Source, SourceState)
            .outerjoin(SourceState, SourceState.source_id == Source.id)
            .order_by(Source.id)
        ).all()
        out = []
        for source, state in rows:
            last_success = state.last_success_at if state else None
            failures = state.consecutive_failures if state else 0
            if not source.enabled:
                status = SourceStatus.disabled
            elif state is None or state.last_attempt_at is None:
                status = SourceStatus.idle
            elif failures >= 3 or last_success is None and state and state.last_attempt_at:
                status = SourceStatus.down
            elif failures or last_success is None or now - last_success > timedelta(hours=3):
                status = SourceStatus.degraded
            else:
                status = SourceStatus.ok
            out.append(
                SourceHealthItem(
                    id=source.id,
                    kind=SourceKind(source.kind),
                    name=source.name,
                    status=status,
                    enabled=source.enabled,
                    last_success_at=last_success,
                    last_attempt_at=state.last_attempt_at if state else None,
                    lag_minutes=int((now - last_success).total_seconds() // 60) if last_success else None,
                    error_count_24h=errors.get(source.id, 0),
                    last_error=state.last_error if state and failures else None,
                    rate_limit_remaining=state.rate_limit_remaining if state else None,
                    items_24h=items.get(source.id, 0),
                )
            )
        return out


class ContentRepository:
    def __init__(self, session: Session):
        self.session = session

    def upsert(self, source_id: str, items: list[ContentItemIn]) -> tuple[int, int]:
        """Insert new items and update changed ones. Returns (new, updated); unchanged items are no-ops.

        An article already stored from another source (same canonical URL) is skipped, so a
        fallback provider never double-counts what the primary already ingested.
        """
        urls = [str(i.url) for i in items]
        elsewhere = set(
            self.session.scalars(
                select(ContentItem.url).where(ContentItem.url.in_(urls), ContentItem.source_id != source_id)
            )
        )
        new = updated = 0
        for item in items:
            if str(item.url) in elsewhere:
                continue
            digest = content_hash(item)
            values = dict(
                source_id=source_id,
                external_id=item.external_id,
                url=str(item.url),
                author=item.author,
                title=item.title,
                text=item.text,
                language=item.language,
                published_at=item.published_at,
                edited_at=item.edited_at,
                deleted=item.deleted,
                engagement=item.engagement,
                raw=item.raw,
                content_hash=digest,
            )
            stmt = insert(ContentItem).values(**values)
            mutable = {k: stmt.excluded[k] for k in values if k not in ("source_id", "external_id")}
            stmt = stmt.on_conflict_do_update(
                constraint="uq_content_source_external",
                set_={**mutable, "updated_at": func.now()},
                where=ContentItem.content_hash != stmt.excluded.content_hash,
            ).returning(literal_column("(xmax = 0)"))
            row = self.session.execute(stmt).first()
            if row is None:
                continue
            if row[0]:
                new += 1
            else:
                updated += 1
        return new, updated


class AnalysisRepository:
    def __init__(self, session: Session):
        self.session = session

    def pending(self, version: str, limit: int) -> list[ContentItem]:
        """Items never analysed under ``version`` or changed since they were."""
        done = (
            select(AnalysisResult.id)
            .where(
                AnalysisResult.content_item_id == ContentItem.id,
                AnalysisResult.analysis_version == version,
                AnalysisResult.created_at >= ContentItem.updated_at,
            )
            .exists()
        )
        stmt = select(ContentItem).where(~ContentItem.deleted, ~done).order_by(ContentItem.id).limit(limit)
        return list(self.session.scalars(stmt))

    def save(self, item_id: int, version: str, result: ItemAnalysis) -> None:
        self.session.execute(
            delete(AnalysisResult).where(
                AnalysisResult.content_item_id == item_id, AnalysisResult.analysis_version == version
            )
        )
        self.session.execute(
            delete(EntityMention).where(
                EntityMention.content_item_id == item_id, EntityMention.analysis_version == version
            )
        )
        self.session.add(
            AnalysisResult(
                content_item_id=item_id,
                analysis_version=version,
                sentiment=result.sentiment,
                sentiment_label=result.sentiment_label,
                relevance=result.relevance,
                confidence=result.confidence,
                topics=result.topics,
            )
        )
        for m in result.mentions:
            self.session.add(
                EntityMention(
                    content_item_id=item_id,
                    entity_id=m.entity.id,
                    matched_text=m.matched_text,
                    span_start=m.start,
                    span_end=m.end,
                    confidence=m.confidence,
                    analysis_version=version,
                )
            )

    def analyzed_rows(self, version: str, since: datetime) -> list[AnalyzedRow]:
        stmt = (
            select(ContentItem, AnalysisResult, Source)
            .join(AnalysisResult, AnalysisResult.content_item_id == ContentItem.id)
            .join(Source, Source.id == ContentItem.source_id)
            .where(
                AnalysisResult.analysis_version == version,
                ContentItem.published_at >= since,
                ~ContentItem.deleted,
            )
        )
        mentions: dict[int, list[str]] = {}
        for item_id, entity_id in self.session.execute(
            select(EntityMention.content_item_id, EntityMention.entity_id).where(
                EntityMention.analysis_version == version
            )
        ):
            mentions.setdefault(item_id, []).append(entity_id)
        return [
            AnalyzedRow(
                item_id=item.id,
                source_kind=source.kind,
                source_weight=source.weight,
                published_at=item.published_at,
                text=item.title or item.text,
                sentiment=result.sentiment,
                sentiment_label=result.sentiment_label,
                relevance=result.relevance,
                confidence=result.confidence,
                topics=result.topics,
                entity_ids=sorted(mentions.get(item.id, [])),
            )
            for item, result, source in self.session.execute(stmt)
        ]


class NarrativeRepository:
    def __init__(self, session: Session):
        self.session = session

    def replace_all(self, builds: list[NarrativeBuild], version: str) -> None:
        """Rebuild narratives and buckets from scratch so aggregation is reproducible."""
        self.session.execute(delete(MetricBucket))
        self.session.execute(delete(NarrativeItem))
        self.session.execute(delete(Narrative))
        for b in builds:
            self.session.add(
                Narrative(
                    id=b.id,
                    title=b.title,
                    summary=b.summary,
                    topics=b.topics,
                    entity_ids=b.entity_ids,
                    analysis_version=version,
                    first_seen_at=b.first_seen_at,
                    last_seen_at=b.last_seen_at,
                )
            )
        self.session.flush()
        for b in builds:
            self.session.add_all(NarrativeItem(narrative_id=b.id, content_item_id=i) for i in b.item_ids)
            self.session.add_all(
                MetricBucket(
                    narrative_id=b.id,
                    bucket_start=start,
                    source_kind=kind,
                    volume=bucket.volume,
                    weighted_sentiment=bucket.weighted_sentiment,
                    weight_total=bucket.weight_total,
                    bullish=bucket.bullish,
                    neutral=bucket.neutral,
                    bearish=bucket.bearish,
                    analysis_version=version,
                )
                for (start, kind), bucket in b.buckets.items()
            )


class PriceRepository:
    def __init__(self, session: Session):
        self.session = session

    def upsert(self, symbol: str, closes: dict[date, float], provider: str) -> int:
        for day, close in closes.items():
            stmt = insert(PriceBar).values(symbol=symbol, day=day, close=close, provider=provider)
            self.session.execute(
                stmt.on_conflict_do_update(
                    constraint="uq_price_bar", set_={"close": stmt.excluded.close, "provider": provider}
                )
            )
        return len(closes)

    def closes(self, symbol: str, start: date, end: date) -> dict[date, float]:
        stmt = select(PriceBar.day, PriceBar.close).where(
            PriceBar.symbol == symbol, PriceBar.day >= start, PriceBar.day <= end
        )
        return dict(self.session.execute(stmt).all())


class NotebookRepository:
    """Saved research snapshots, stored as their full API contract."""

    def __init__(self, session: Session):
        self.session = session

    def all(self) -> list[ResearchSnapshot]:
        rows = self.session.scalars(
            select(ResearchSnapshotRow).order_by(ResearchSnapshotRow.created_at.desc())
        )
        return [ResearchSnapshot.model_validate(r.payload) for r in rows]

    def get(self, snapshot_id: str) -> ResearchSnapshot | None:
        row = self.session.get(ResearchSnapshotRow, snapshot_id)
        return ResearchSnapshot.model_validate(row.payload) if row else None

    def put(self, snapshot: ResearchSnapshot) -> None:
        values = dict(
            title=snapshot.title,
            created_at=snapshot.created_at,
            updated_at=snapshot.updated_at,
            payload=snapshot.model_dump(mode="json"),
        )
        stmt = insert(ResearchSnapshotRow).values(id=snapshot.id, **values)
        self.session.execute(stmt.on_conflict_do_update(index_elements=[ResearchSnapshotRow.id], set_=values))

    def delete(self, snapshot_id: str) -> bool:
        result = self.session.execute(
            delete(ResearchSnapshotRow).where(ResearchSnapshotRow.id == snapshot_id)
        )
        return bool(result.rowcount)


class ReadRepository:
    """Queries behind the API's database store."""

    def __init__(self, session: Session):
        self.session = session

    def narratives(self) -> list[Narrative]:
        return list(self.session.scalars(select(Narrative).order_by(Narrative.id)))

    def narrative(self, narrative_id: str) -> Narrative | None:
        return self.session.get(Narrative, narrative_id)

    def entities(self, ids: list[str] | None = None) -> list[Entity]:
        stmt = select(Entity).order_by(Entity.symbol)
        if ids is not None:
            stmt = stmt.where(Entity.id.in_(ids))
        return list(self.session.scalars(stmt))

    def buckets(self, start: datetime, end: datetime, narrative_id: str | None = None) -> list[MetricBucket]:
        stmt = select(MetricBucket).where(MetricBucket.bucket_start >= start, MetricBucket.bucket_start < end)
        if narrative_id:
            stmt = stmt.where(MetricBucket.narrative_id == narrative_id)
        return list(self.session.scalars(stmt.order_by(MetricBucket.bucket_start)))

    def item_stats(self, start: datetime, end: datetime, version: str) -> dict[str, tuple[int, float]]:
        """Per narrative: distinct contributing sources and mean analysis confidence in the window.

        News feeds aggregate many publishers, so each publisher domain counts as a source.
        """
        origin = case(
            (Source.kind == "news", func.coalesce(ContentItem.author, ContentItem.source_id)),
            else_=ContentItem.source_id,
        )
        stmt = (
            select(
                NarrativeItem.narrative_id,
                func.count(func.distinct(origin)),
                func.avg(AnalysisResult.confidence),
            )
            .join(ContentItem, ContentItem.id == NarrativeItem.content_item_id)
            .join(Source, Source.id == ContentItem.source_id)
            .join(
                AnalysisResult,
                (AnalysisResult.content_item_id == ContentItem.id)
                & (AnalysisResult.analysis_version == version),
            )
            .where(ContentItem.published_at >= start, ContentItem.published_at < end)
            .group_by(NarrativeItem.narrative_id)
        )
        return {nid: (sources, float(conf or 0)) for nid, sources, conf in self.session.execute(stmt)}

    def evidence(self, narrative_id: str, before: datetime | None, version: str) -> list[tuple]:
        """(item, analysis, source, mentioned symbols) newest first."""
        stmt = (
            select(ContentItem, AnalysisResult, Source)
            .join(NarrativeItem, NarrativeItem.content_item_id == ContentItem.id)
            .join(
                AnalysisResult,
                (AnalysisResult.content_item_id == ContentItem.id)
                & (AnalysisResult.analysis_version == version),
            )
            .join(Source, Source.id == ContentItem.source_id)
            .where(NarrativeItem.narrative_id == narrative_id)
            .order_by(ContentItem.published_at.desc(), ContentItem.id.desc())
        )
        if before is not None:
            stmt = stmt.where(ContentItem.published_at <= before)
        rows = self.session.execute(stmt).all()
        symbols: dict[int, list[str]] = {}
        ids = [item.id for item, _, _ in rows]
        if ids:
            for item_id, symbol in self.session.execute(
                select(EntityMention.content_item_id, Entity.symbol)
                .join(Entity, Entity.id == EntityMention.entity_id)
                .where(EntityMention.content_item_id.in_(ids), EntityMention.analysis_version == version)
            ):
                symbols.setdefault(item_id, []).append(symbol)
        return [(item, result, source, sorted(symbols.get(item.id, []))) for item, result, source in rows]

    def daily_sentiment(
        self, start: datetime, end: datetime, version: str, min_relevance: float
    ) -> dict[date, dict[str, tuple[float, float, int]]]:
        """Per UTC day and source kind: (sum of sentiment x weight, sum of weight, items)."""
        day = func.date(func.timezone("UTC", ContentItem.published_at))
        stmt = (
            select(
                day,
                Source.kind,
                func.sum(AnalysisResult.sentiment * Source.weight),
                func.sum(Source.weight),
                func.count(),
            )
            .join(AnalysisResult, AnalysisResult.content_item_id == ContentItem.id)
            .join(Source, Source.id == ContentItem.source_id)
            .where(
                AnalysisResult.analysis_version == version,
                AnalysisResult.relevance >= min_relevance,
                ContentItem.published_at >= start,
                ContentItem.published_at < end,
                ~ContentItem.deleted,
            )
            .group_by(day, Source.kind)
        )
        out: dict[date, dict[str, tuple[float, float, int]]] = {}
        for d, kind, weighted, weight, count in self.session.execute(stmt):
            out.setdefault(d, {})[kind] = (float(weighted), float(weight), count)
        return out
