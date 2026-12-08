"""Link consolidated daily text sentiment to same-day stock motion."""

import bisect
import math
from datetime import date
from typing import NamedTuple

from tradinglab_analysis.sentiment import label
from tradinglab_core.schemas import ReactionDay, ReactionSummary


class DaySentiment(NamedTuple):
    score: float  # source-kind-balanced weighted mean sentiment
    items: int
    source_mix: dict[str, int] = {}  # items per source kind behind the score


def daily_reaction(
    symbol: str, daily: dict[date, DaySentiment], closes: dict[date, float], horizon: int = 0
) -> list[ReactionDay]:
    """Pair each day's consolidated sentiment with a close-to-close return.

    ``horizon=0`` (same day): the move from the previous close into that day's close, so
    weekends and holidays carry no return and get no agreement verdict.
    ``horizon=1`` (next session): the move from the last close on or before the day to
    the next close after it, which asks whether the text came before the move.
    """
    trading_days = sorted(closes)
    out = []
    for day in sorted(daily):
        score, items, mix = daily[day]
        signal = label(score)
        ret = None
        if horizon == 0:
            i = bisect.bisect_left(trading_days, day)
            if i < len(trading_days) and trading_days[i] == day and i > 0:
                ret = closes[day] / closes[trading_days[i - 1]] - 1
        else:
            i = bisect.bisect_right(trading_days, day)
            if 0 < i < len(trading_days):
                ret = closes[trading_days[i]] / closes[trading_days[i - 1]] - 1
        agreement = None if ret is None or signal == 0 or ret == 0 else (ret > 0) == (signal > 0)
        out.append(
            ReactionDay(
                day=day,
                symbol=symbol,
                sentiment_signal=signal,
                sentiment_score=round(score, 3),
                items=items,
                source_mix=dict(mix),
                price_return=round(ret, 4) if ret is not None else None,
                agreement=agreement,
            )
        )
    return out


def pearson(pairs: list[tuple[float, float]]) -> float | None:
    if len(pairs) < 3:
        return None
    xs, ys = zip(*pairs, strict=True)
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    sx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    sy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if not sx or not sy:
        return None
    return round(sum((x - mx) * (y - my) for x, y in pairs) / (sx * sy), 3)


def summarize(symbol: str, history: list[ReactionDay]) -> ReactionSummary:
    directional = [d for d in history if d.agreement is not None]
    pairs = [(d.sentiment_score, d.price_return) for d in history if d.price_return is not None]
    return ReactionSummary(
        symbol=symbol,
        days=len(history),
        directional_days=len(directional),
        hit_rate=round(sum(d.agreement for d in directional) / len(directional), 3) if directional else None,
        correlation=pearson(pairs),
        history=history,
    )
