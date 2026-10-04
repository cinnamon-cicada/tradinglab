"""Link consolidated daily text sentiment to same-day stock motion."""

import math
from datetime import date

from tradinglab_analysis.sentiment import label
from tradinglab_core.schemas import ReactionDay, ReactionSummary


def daily_reaction(
    symbol: str, daily: dict[date, tuple[float, int]], closes: dict[date, float]
) -> list[ReactionDay]:
    """``daily`` maps day -> (weighted mean sentiment, item count); ``closes`` maps day -> close.

    The return for a day is close-to-close from the previous available close, so weekends
    and holidays carry no return and are reported without an agreement verdict.
    """
    trading_days = sorted(closes)
    previous = {d: trading_days[i - 1] for i, d in enumerate(trading_days) if i}
    out = []
    for day in sorted(daily):
        score, items = daily[day]
        signal = label(score)
        ret = closes[day] / closes[previous[day]] - 1 if day in previous else None
        agreement = None if ret is None or signal == 0 or ret == 0 else (ret > 0) == (signal > 0)
        out.append(
            ReactionDay(
                day=day,
                symbol=symbol,
                sentiment_signal=signal,
                sentiment_score=round(score, 3),
                items=items,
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
