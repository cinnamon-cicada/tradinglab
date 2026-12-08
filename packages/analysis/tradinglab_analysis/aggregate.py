"""Narrative clustering and hourly metric buckets.

Baseline clustering is entity-centric: every relevant item joins the narrative of
each entity it mentions. Buckets are pure functions of stored analysis results, so
re-running aggregation reproduces identical metrics.
"""

from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from tradinglab_core.catalog import ENTITIES_BY_ID

RELEVANCE_THRESHOLD = 0.6
MIN_ITEMS = 2
CO_MENTION_SHARE = 0.3


@dataclass(frozen=True)
class AnalyzedRow:
    item_id: int
    source_kind: str
    source_weight: float
    published_at: datetime
    text: str
    sentiment: float
    sentiment_label: int
    relevance: float
    confidence: float
    topics: list[str]
    entity_ids: list[str]


@dataclass
class Bucket:
    volume: int = 0
    weighted_sentiment: float = 0.0
    weight_total: float = 0.0
    bullish: int = 0
    neutral: int = 0
    bearish: int = 0


@dataclass
class NarrativeBuild:
    id: str
    title: str
    summary: str
    topics: list[str]
    entity_ids: list[str]
    first_seen_at: datetime
    last_seen_at: datetime
    item_ids: list[int]
    buckets: dict[tuple[datetime, str], Bucket] = field(default_factory=dict)


def hour_floor(ts: datetime) -> datetime:
    return ts.replace(minute=0, second=0, microsecond=0)


def build_buckets(rows: list[AnalyzedRow]) -> dict[tuple[datetime, str], Bucket]:
    buckets: dict[tuple[datetime, str], Bucket] = defaultdict(Bucket)
    for row in rows:
        b = buckets[(hour_floor(row.published_at), row.source_kind)]
        b.volume += 1
        b.weighted_sentiment += row.sentiment * row.source_weight
        b.weight_total += row.source_weight
        if row.sentiment_label > 0:
            b.bullish += 1
        elif row.sentiment_label < 0:
            b.bearish += 1
        else:
            b.neutral += 1
    return dict(buckets)


def balanced_sentiment(parts: Iterable[tuple[str, float, float]]) -> float | None:
    """Mean of per-source-kind weighted means, from ``(kind, sum of sentiment x weight, weight)``.

    Each source kind present counts equally, so a high-volume kind (a busy subreddit)
    cannot drown out another (news). Within a kind, items are weighted by source weight.
    """
    totals: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])
    for kind, weighted, weight in parts:
        totals[kind][0] += weighted
        totals[kind][1] += weight
    means = [weighted / weight for weighted, weight in totals.values() if weight]
    return sum(means) / len(means) if means else None


def weighted_mean(rows: list[AnalyzedRow]) -> float:
    parts = ((r.source_kind, r.sentiment * r.source_weight, r.source_weight) for r in rows)
    return balanced_sentiment(parts) or 0.0


def describe(entity_name: str, rows: list[AnalyzedRow], now: datetime) -> str:
    recent = [r for r in rows if r.published_at > now - timedelta(hours=24)]
    prior = [r for r in rows if now - timedelta(hours=48) < r.published_at <= now - timedelta(hours=24)]
    kinds = len({r.source_kind for r in recent})
    if not recent:
        return f"No new coverage of {entity_name} in the last 24 hours; {len(rows)} items in the window."
    mood = weighted_mean(recent)
    tone = "bullish" if mood > 0.15 else "bearish" if mood < -0.15 else "mixed"
    shift = ""
    if prior:
        delta = mood - weighted_mean(prior)
        shift = f", {'up' if delta > 0 else 'down'} {abs(delta):.2f} from the prior day"
    return (
        f"{len(recent)} items from {kinds} source type{'s' * (kinds != 1)} in the last 24 hours read "
        f"{tone} on {entity_name} (mean sentiment {mood:+.2f}{shift})."
    )


def build_narratives(rows: list[AnalyzedRow], now: datetime) -> list[NarrativeBuild]:
    members: dict[str, list[AnalyzedRow]] = defaultdict(list)
    for row in rows:
        if row.relevance >= RELEVANCE_THRESHOLD:
            for entity_id in row.entity_ids:
                members[entity_id].append(row)
    out = []
    used_titles: set[int] = set()
    # Larger narratives pick their headline first; each item titles at most one narrative.
    for entity_id, group in sorted(members.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        if len(group) < MIN_ITEMS:
            continue
        entity = ENTITIES_BY_ID[entity_id]
        co = Counter(e for r in group for e in r.entity_ids if e != entity_id)
        related = [e for e, n in co.most_common() if n / len(group) >= CO_MENTION_SHARE]
        topics = [t for t, _ in Counter(t for r in group for t in r.topics).most_common(3)]
        # Title with the most confident, most opinionated recent headline: traceable to one item.
        lead = max(
            group,
            key=lambda r: (
                r.item_id not in used_titles,
                r.published_at > now - timedelta(hours=48),
                r.confidence * abs(r.sentiment),
            ),
        )
        used_titles.add(lead.item_id)
        out.append(
            NarrativeBuild(
                id=entity_id,
                title=lead.text if len(lead.text) <= 120 else lead.text[:117] + "…",
                summary=describe(entity.name, group, now),
                topics=topics,
                entity_ids=[entity_id, *related],
                first_seen_at=min(r.published_at for r in group),
                last_seen_at=max(r.published_at for r in group),
                item_ids=sorted(r.item_id for r in group),
                buckets=build_buckets(group),
            )
        )
    return sorted(out, key=lambda n: n.id)
