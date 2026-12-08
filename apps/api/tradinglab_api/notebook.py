"""Research notebook: saved snapshots of narratives, their evidence, and the reader's thesis.

A snapshot is captured from the read store at save time and stored whole, so it can be
revisited after narratives are rebuilt or their items expire. ``NotebookStore`` is the
write-side counterpart of ``ResearchStore``: ``MemoryNotebook`` backs fixture mode (it
lasts for the life of the API process) and ``DatabaseNotebook`` persists to PostgreSQL.
"""

import uuid
from datetime import datetime
from typing import Protocol

from tradinglab_api.store import NotFoundError, ResearchStore
from tradinglab_core.schemas import ResearchSnapshot, SnapshotCreate, SnapshotUpdate
from tradinglab_database.repositories import NotebookRepository
from tradinglab_database.session import session_scope

EVIDENCE_PER_NARRATIVE = 10
DISCLAIMER = (
    "Research notes captured from Tradinglab. Metrics are descriptive and may be "
    "incomplete; this is not a trade recommendation or financial advice."
)


class NotebookStore(Protocol):
    def all(self) -> list[ResearchSnapshot]: ...
    def get(self, snapshot_id: str) -> ResearchSnapshot: ...
    def put(self, snapshot: ResearchSnapshot) -> None: ...
    def delete(self, snapshot_id: str) -> None: ...


class MemoryNotebook:
    def __init__(self):
        self._snapshots: dict[str, ResearchSnapshot] = {}

    def all(self) -> list[ResearchSnapshot]:
        return sorted(self._snapshots.values(), key=lambda s: s.created_at, reverse=True)

    def get(self, snapshot_id: str) -> ResearchSnapshot:
        if snapshot_id not in self._snapshots:
            raise NotFoundError(snapshot_id, "Snapshot")
        return self._snapshots[snapshot_id]

    def put(self, snapshot: ResearchSnapshot) -> None:
        self._snapshots[snapshot.id] = snapshot

    def delete(self, snapshot_id: str) -> None:
        if self._snapshots.pop(snapshot_id, None) is None:
            raise NotFoundError(snapshot_id, "Snapshot")


class DatabaseNotebook:
    def __init__(self, database_url: str):
        self.url = database_url

    def all(self) -> list[ResearchSnapshot]:
        with session_scope(self.url) as session:
            return NotebookRepository(session).all()

    def get(self, snapshot_id: str) -> ResearchSnapshot:
        with session_scope(self.url) as session:
            snapshot = NotebookRepository(session).get(snapshot_id)
        if snapshot is None:
            raise NotFoundError(snapshot_id, "Snapshot")
        return snapshot

    def put(self, snapshot: ResearchSnapshot) -> None:
        with session_scope(self.url) as session:
            NotebookRepository(session).put(snapshot)

    def delete(self, snapshot_id: str) -> None:
        with session_scope(self.url) as session:
            if not NotebookRepository(session).delete(snapshot_id):
                raise NotFoundError(snapshot_id, "Snapshot")


def capture(store: ResearchStore, request: SnapshotCreate, now: datetime) -> ResearchSnapshot:
    """Freeze each narrative's current detail and newest evidence alongside the reader's notes."""
    ids = list(dict.fromkeys(request.narrative_ids))
    narratives = [store.narrative(i) for i in ids]
    symbols = list(dict.fromkeys(e.symbol for n in narratives for e in n.entities[:1]))
    return ResearchSnapshot(
        id=uuid.uuid4().hex[:12],
        title=request.title.strip(),
        thesis=request.thesis,
        invalidation=request.invalidation,
        notes=request.notes,
        filters=request.filters,
        created_at=now,
        updated_at=now,
        narrative_ids=ids,
        symbols=symbols,
        narratives=narratives,
        evidence={i: store.evidence(i, None)[:EVIDENCE_PER_NARRATIVE] for i in ids},
    )


def revise(snapshot: ResearchSnapshot, patch: SnapshotUpdate, now: datetime) -> ResearchSnapshot:
    """Apply note edits. Captured metrics and evidence never change after saving."""
    changes = patch.model_dump(exclude_none=True)
    return snapshot.model_copy(update={**changes, "updated_at": now}) if changes else snapshot


def _signed(value: float | None) -> str:
    return "—" if value is None else f"{value:+.2f}"


def to_markdown(snapshot: ResearchSnapshot) -> str:
    """Compact, self-contained report of a snapshot for sharing outside the app."""
    stamp = "%Y-%m-%d %H:%M UTC"
    versions = sorted({n.analysis_version for n in snapshot.narratives})
    lines = [
        f"# {snapshot.title}",
        "",
        f"Captured {snapshot.created_at.strftime(stamp)} · last edited {snapshot.updated_at.strftime(stamp)}"
        f" · analysis {', '.join(versions)}",
        "",
        f"> {DISCLAIMER}",
        "",
    ]
    for heading, body in (
        ("Thesis", snapshot.thesis),
        ("Invalidation condition", snapshot.invalidation),
        ("Notes", snapshot.notes),
    ):
        lines += [f"## {heading}", "", body.strip() or "_None recorded._", ""]

    lines += [
        "## Narratives at capture",
        "",
        "| Narrative | Assets | Attention 24h | Sentiment | Shift | Signal | Confidence | Sources | Flags |",
        "| --- | --- | ---: | ---: | ---: | --- | ---: | --- | --- |",
    ]
    for n in snapshot.narratives:
        signal = {1: "Bullish", -1: "Bearish"}.get(n.daily_signal, "Neutral")
        mix = ", ".join(f"{k} {v}" for k, v in sorted(n.source_mix.items())) or "—"
        lines.append(
            "| "
            + " | ".join(
                str(v).replace("|", "\\|").replace("\n", " ")
                for v in (
                    n.title,
                    " ".join(e.symbol for e in n.entities),
                    n.metrics.attention,
                    _signed(n.metrics.sentiment),
                    _signed(n.metrics.sentiment_shift),
                    signal,
                    f"{n.confidence:.2f}",
                    mix,
                    ", ".join(n.flags) or "—",
                )
            )
            + " |"
        )
    lines.append("")
    reactions = [n for n in snapshot.narratives if n.reaction and n.reaction.days]
    if reactions:
        lines += [
            "Sentiment vs. same-day return (descriptive, not predictive):",
            "",
        ]
        for n in reactions:
            r = n.reaction
            hit = "—" if r.hit_rate is None else f"{r.hit_rate:.0%}"
            lines.append(
                f"- {r.symbol}: hit rate {hit} over {r.directional_days} directional days, "
                f"correlation {_signed(r.correlation)} over {r.days} days"
            )
        lines.append("")

    lines += ["## Evidence", ""]
    for n in snapshot.narratives:
        lines += [f"### {n.title}", ""]
        items = snapshot.evidence.get(n.id, [])
        if not items:
            lines.append("_No evidence captured._")
        for e in items:
            headline = (e.title or e.excerpt[:120]).replace("\n", " ")
            lines.append(
                f"- {e.published_at.strftime('%Y-%m-%d %H:%M')} · {e.source_name}"
                f"{f' · {e.author}' if e.author and e.author != e.source_name else ''} · "
                f"sentiment {_signed(e.sentiment)} · [{headline}]({e.url})"
            )
        lines.append("")
    if snapshot.filters:
        lines += ["## View when saved", ""]
        lines += [f"- {k}: {v}" for k, v in sorted(snapshot.filters.items())]
        lines.append("")
    return "\n".join(lines)
