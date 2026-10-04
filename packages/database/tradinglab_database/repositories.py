"""Repository boundaries: the only modules that issue SQL against the schema."""

import hashlib
from datetime import datetime, timedelta

from sqlalchemy import func, literal_column, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from tradinglab_core.catalog import ENTITIES, SOURCES
from tradinglab_core.schemas import ContentItemIn, SourceHealthItem, SourceKind, SourceStatus
from tradinglab_database.models import ContentItem, Entity, FetchRun, Source, SourceState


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
