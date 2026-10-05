"""Generate the deterministic prototype data set used by fixture mode and UI tests.

Run: uv run python scripts/build_prototype_fixtures.py
"""

import json
import math
import random
from datetime import UTC, datetime, timedelta

from tradinglab_analysis.reaction import daily_reaction, summarize
from tradinglab_analysis.sentiment import label
from tradinglab_core.catalog import ENTITIES_BY_ID, SOURCES
from tradinglab_core.schemas import (
    EntityRef,
    EvidenceItem,
    MarketOverview,
    NarrativeDetail,
    NarrativeMetrics,
    PricePoint,
    ReactionDay,
    SourceHealthItem,
    SourceStatus,
    TickerItem,
    TimelineBucket,
)
from tradinglab_core.settings import get_settings

VERSION = "prototype-1"
NOW = datetime(2026, 10, 2, 20, 0, tzinfo=UTC)
HOURS = 24 * 7

NARRATIVES = [
    dict(
        id="nvda-blackwell-demand",
        title="Blackwell demand outruns supply",
        entities=["nvda", "amd"],
        topics=["ai capex", "earnings", "supply chain"],
        drift=0.45,
        base=14,
        surge=0.75,
        price=(181.0, 0.012),
        summary="Channel checks and supplier commentary point to sold-out accelerator capacity into next year.",
    ),
    dict(
        id="fed-cut-odds",
        title="Rate-cut odds reprice after payrolls",
        entities=["fed", "tlt", "spy"],
        topics=["macro", "rates", "labor"],
        drift=0.1,
        base=22,
        surge=0.55,
        price=(668.0, 0.004),
        summary="A soft payrolls print revived bets on a December cut; long-duration bonds rallied.",
    ),
    dict(
        id="tsla-robotaxi-scrutiny",
        title="Robotaxi rollout meets regulator scrutiny",
        entities=["tsla"],
        topics=["autonomy", "regulation"],
        drift=-0.3,
        base=18,
        surge=0.9,
        price=(436.0, 0.022),
        summary="An NHTSA information request after rider incidents collides with expansion plans.",
    ),
    dict(
        id="aapl-iphone-cycle",
        title="iPhone upgrade cycle looks muted",
        entities=["aapl"],
        topics=["consumer", "hardware", "earnings"],
        drift=-0.15,
        base=9,
        surge=0.2,
        price=(255.0, 0.008),
        summary="Carrier data and lead times suggest a softer upgrade cycle than bulls expected.",
    ),
    dict(
        id="gme-options-frenzy",
        title="GameStop call volume spikes again",
        entities=["gme"],
        topics=["options flow", "retail"],
        drift=0.35,
        base=6,
        surge=1.6,
        price=(24.5, 0.045),
        summary="Unusual short-dated call activity and a cryptic post reignite retail interest.",
    ),
    dict(
        id="msft-azure-capacity",
        title="Azure capacity constraints ease",
        entities=["msft"],
        topics=["cloud", "ai capex"],
        drift=0.25,
        base=8,
        surge=0.3,
        price=(515.0, 0.009),
        summary="New data-center capacity coming online could lift Azure growth reacceleration.",
    ),
    dict(
        id="jpm-credit-warning",
        title="Bank CEOs warn on consumer credit",
        entities=["jpm", "spy"],
        topics=["credit", "banks"],
        drift=-0.4,
        base=7,
        surge=0.4,
        price=(306.0, 0.011),
        summary="Rising card delinquencies and cautious guidance spark a debate about late-cycle credit.",
    ),
    dict(
        id="btc-etf-inflows",
        title="Bitcoin ETF inflows hit monthly high",
        entities=["btc"],
        topics=["crypto", "flows"],
        drift=0.3,
        base=11,
        surge=0.5,
        price=(118500.0, 0.025),
        summary="Spot ETF creations accelerated as treasury-company buying continued.",
    ),
    dict(
        id="pltr-valuation-debate",
        title="Palantir valuation debate intensifies",
        entities=["pltr"],
        topics=["valuation", "government contracts"],
        drift=0.0,
        base=5,
        surge=0.65,
        price=(182.0, 0.03),
        summary="Short-seller commentary and a new defense contract pull sentiment in both directions.",
    ),
]

PHRASES = {
    1: [
        "{n} looks set to beat estimates",
        "strong demand keeps lifting {n}",
        "buying more {s} on this dip",
        "upgrade cycle for {n} is accelerating",
        "{s} breakout above resistance",
        "bullish on {n} into the print",
    ],
    0: [
        "{n} reports next week; watching guidance",
        "what are people's price targets for {s}?",
        "{n} volume is elevated today",
        "comparing {s} against the sector",
        "{n} filing details released",
    ],
    -1: [
        "{n} faces a serious slowdown",
        "selling my {s} position, risk is rising",
        "{n} guidance cut looks likely",
        "regulators are circling {n}",
        "{s} breaks down below support",
        "bearish on {n}, margins under pressure",
    ],
}


def build_narrative(spec: dict, rng: random.Random, active_sources: list) -> tuple:
    entities = [ENTITIES_BY_ID[e] for e in spec["entities"]]
    lead = entities[0]
    timeline, evidence, reaction = [], [], []
    price, vol = spec["price"]
    closes = []
    for h in range(HOURS):
        start = NOW - timedelta(hours=HOURS - h)
        diurnal = 0.6 + 0.4 * math.sin((start.hour - 9) / 24 * 2 * math.pi)
        ramp = 1 + spec["surge"] * max(0.0, (h - HOURS * 0.7) / (HOURS * 0.3)) ** 2
        volume = max(0, int(rng.gauss(spec["base"] * diurnal * ramp, 2)))
        sentiment = max(-1.0, min(1.0, spec["drift"] * (0.4 + 0.6 * h / HOURS) + rng.gauss(0, 0.18)))
        mix, counts = {}, {1: 0, 0: 0, -1: 0}
        for _ in range(volume):
            src = rng.choice(active_sources)
            mix[src.kind.value] = mix.get(src.kind.value, 0) + 1
            counts[label(sentiment + rng.gauss(0, 0.4))] += 1
        if start.hour == 20:
            price *= 1 + rng.gauss(spec["drift"] * vol * 0.6, vol)
            closes.append((start.date(), price))
        timeline.append(
            TimelineBucket(
                start=start,
                end=start + timedelta(hours=1),
                volume=volume,
                sentiment=round(sentiment, 3) if volume else None,
                bullish=counts[1],
                neutral=counts[0],
                bearish=counts[-1],
                source_mix=mix,
                price_close=round(price, 2),
            )
        )
        for _ in range(min(volume, 1 if rng.random() < 0.7 else 2)):
            src = rng.choice(active_sources)
            score = max(-1.0, min(1.0, sentiment + rng.gauss(0, 0.25)))
            ent = rng.choice(entities)
            text = rng.choice(PHRASES[label(score)]).format(n=ent.name, s=ent.symbol)
            published = start + timedelta(minutes=rng.randint(0, 59))
            idx = len(evidence)
            evidence.append(
                EvidenceItem(
                    id=f"{spec['id']}-ev{idx}",
                    source_kind=src.kind,
                    source_name=src.name,
                    url=f"https://example.com/{src.kind.value}/{spec['id']}/{idx}",
                    author=None if src.kind == "news" else f"user{rng.randint(100, 999)}",
                    title=f"{text[0].upper()}{text[1:]}" if src.kind == "news" else None,
                    excerpt=f"{text[0].upper()}{text[1:]}. {spec['summary']}",
                    published_at=published,
                    sentiment=round(score, 3),
                    confidence=round(rng.uniform(0.55, 0.95), 2),
                    entities=[e.symbol for e in entities],
                    analysis_version=VERSION,
                )
            )
    for i, (day, close) in enumerate(closes):
        day_buckets = [b for b in timeline if b.start.date() == day and b.sentiment is not None]
        items = sum(b.volume for b in day_buckets)
        score = sum(b.sentiment * b.volume for b in day_buckets) / items if items else 0.0
        ret = close / closes[i - 1][1] - 1 if i else None
        sig = label(score)
        reaction.append(
            ReactionDay(
                day=day,
                symbol=lead.market_symbol,
                sentiment_signal=sig,
                sentiment_score=round(score, 3),
                items=items,
                price_return=round(ret, 4) if ret is not None else None,
                agreement=None if ret is None or sig == 0 else (ret > 0) == (sig > 0),
            )
        )
    return timeline, evidence[::-1], reaction


def build_market(out: dict) -> MarketOverview:
    """Market-wide daily sentiment (all narratives, volume-weighted) against SPY, plus the ticker tape.

    Uses no randomness, so the narrative data above is unchanged by adding it.
    """
    spy = out["timelines"]["fed-cut-odds"]  # the Fed narrative's lead entity trades through SPY
    closes = {}
    for bucket in spy:
        closes[datetime.fromisoformat(bucket["start"]).date()] = bucket["price_close"]
    totals: dict = {}
    for timeline in out["timelines"].values():
        for bucket in timeline:
            if bucket["sentiment"] is None:
                continue
            day = datetime.fromisoformat(bucket["start"]).date()
            weighted, count = totals.get(day, (0.0, 0))
            totals[day] = (weighted + bucket["sentiment"] * bucket["volume"], count + bucket["volume"])
    daily = {d: (w / n, n) for d, (w, n) in totals.items() if n}
    tickers = []
    for n in out["narratives"]:
        lead = ENTITIES_BY_ID[n["entities"][0]["id"]]
        if lead.kind == "macro":
            continue
        history = n["reaction"]["history"]
        tickers.append(
            TickerItem(
                symbol=lead.symbol,
                name=lead.name,
                narrative_id=n["id"],
                close=out["timelines"][n["id"]][-1]["price_close"],
                change=history[-1]["price_return"] if history else None,
                sentiment=n["metrics"]["sentiment"],
                signal=n["daily_signal"],
            )
        )
    reaction = summarize("SPY", daily_reaction("SPY", daily, closes))
    latest = reaction.history[-1]
    # The benchmark leads the ticker list and is the default selection.
    benchmark = TickerItem(
        symbol="SPY",
        name="S&P 500",
        narrative_id=None,
        close=closes[max(closes)],
        change=latest.price_return,
        sentiment=latest.sentiment_score,
        signal=latest.sentiment_signal,
    )
    return MarketOverview(
        generated_at=NOW,
        symbol="SPY",
        name="S&P 500",
        closes=[PricePoint(day=d, close=c) for d, c in sorted(closes.items())],
        reaction=reaction,
        tickers=[benchmark, *sorted(tickers, key=lambda t: t.symbol)],
        flags=[],
    )


def main() -> None:
    rng = random.Random(7)
    # The prototype shows every source as if enabled, so the UI can be evaluated with a full mix.
    sources = SOURCES
    out = {"generated_at": NOW.isoformat(), "narratives": [], "timelines": {}, "evidence": {}}
    for spec in NARRATIVES:
        active = rng.sample(sources, k=rng.randint(4, 12))
        timeline, evidence, reaction = build_narrative(spec, rng, active)
        last24, prev24 = timeline[-24:], timeline[-48:-24]
        att, prev_att = sum(b.volume for b in last24), sum(b.volume for b in prev24) or 1

        def mean(bs):
            n = sum(b.volume for b in bs if b.sentiment is not None)
            return sum(b.sentiment * b.volume for b in bs if b.sentiment is not None) / n if n else 0.0

        mix: dict[str, int] = {}
        for b in last24:
            for k, v in b.source_mix.items():
                mix[k] = mix.get(k, 0) + v
        flags = []
        conf = round(min(0.95, 0.4 + att / 900), 2)
        if conf < 0.55:
            flags.append("low_confidence")
        if spec["id"] == "pltr-valuation-debate":
            flags.append("partial")
        lead = ENTITIES_BY_ID[spec["entities"][0]]
        detail = NarrativeDetail(
            id=spec["id"],
            title=spec["title"],
            topics=spec["topics"],
            entities=[
                EntityRef(id=e.id, symbol=e.symbol, name=e.name, kind=e.kind)
                for e in (ENTITIES_BY_ID[x] for x in spec["entities"])
            ],
            metrics=NarrativeMetrics(
                attention=att,
                velocity=round(att / prev_att - 1, 3),
                sentiment=round(mean(last24), 3),
                sentiment_shift=round(mean(last24) - mean(prev24), 3),
                source_diversity=len({e.source_name for e in evidence[:80]}),
                last_seen_at=max(e.published_at for e in evidence),
            ),
            daily_signal=label(mean(last24)),
            confidence=conf,
            flags=flags,
            sparkline=[sum(b.volume for b in timeline[i : i + 6]) for i in range(HOURS - 48, HOURS, 6)],
            source_mix=mix,
            summary=spec["summary"],
            baseline_attention=round(sum(b.volume for b in timeline[:-24]) / (HOURS - 24), 2),
            baseline_sentiment=round(mean(timeline[:-24]), 3),
            analysis_version=VERSION,
            reaction=summarize(lead.market_symbol, reaction),
        )
        out["narratives"].append(detail.model_dump(mode="json"))
        out["timelines"][spec["id"]] = [b.model_dump(mode="json") for b in timeline]
        out["evidence"][spec["id"]] = [e.model_dump(mode="json") for e in evidence]
    out["market"] = build_market(out).model_dump(mode="json")
    out["health"] = [
        SourceHealthItem(
            id=s.key,
            kind=s.kind,
            name=s.name,
            status=SourceStatus.ok if i % 9 else SourceStatus.degraded if i % 2 else SourceStatus.down,
            enabled=True,
            last_success_at=NOW - timedelta(minutes=5 + 7 * i),
            last_attempt_at=NOW - timedelta(minutes=2 + i),
            lag_minutes=5 + 7 * i,
            error_count_24h=0 if i % 9 else 4,
            last_error=None if i % 9 else "HTTP 429 rate limited",
            rate_limit_remaining=None if s.kind == "news" else 600 - 13 * i,
            items_24h=40 + 17 * (i % 7),
        ).model_dump(mode="json")
        for i, s in enumerate(SOURCES[:14])
    ]
    path = get_settings().fixtures_dir / "prototype" / "dataset.json"
    path.write_text(json.dumps(out, separators=(",", ":")))
    print(f"wrote {path} ({path.stat().st_size // 1024} KiB)")


if __name__ == "__main__":
    main()
