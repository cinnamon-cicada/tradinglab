"""Database-backed read store."""

from collections.abc import Callable
from datetime import UTC, datetime

from tradinglab_api.store import NotFoundError, SignalQuery
from tradinglab_core.schemas import EntityRef, EvidenceItem, NarrativeDetail, SourceHealthItem, TimelineBucket
from tradinglab_core.settings import Settings
from tradinglab_database.repositories import SourceRepository
from tradinglab_database.session import session_scope


class DatabaseStore:
    def __init__(self, settings: Settings, clock: Callable[[], datetime] | None = None):
        self.url = settings.database_url
        self.clock = clock or (lambda: datetime.now(UTC))

    def now(self) -> datetime:
        return self.clock()

    def narratives(self, query: SignalQuery) -> list[NarrativeDetail]:
        return []

    def narrative(self, narrative_id: str) -> NarrativeDetail:
        raise NotFoundError(narrative_id)

    def timeline(self, narrative_id: str, start: datetime, end: datetime) -> list[TimelineBucket]:
        raise NotFoundError(narrative_id)

    def evidence(self, narrative_id: str, before: datetime | None) -> list[EvidenceItem]:
        raise NotFoundError(narrative_id)

    def entities(self) -> list[EntityRef]:
        return []

    def source_health(self) -> list[SourceHealthItem]:
        with session_scope(self.url) as session:
            return SourceRepository(session).health(self.now())
