"""Daily close providers for market-reaction analysis."""

import csv
from datetime import date, timedelta
from pathlib import Path
from typing import Protocol

from tradinglab_connectors.base import TransientError


class PriceProvider(Protocol):
    name: str

    def daily_closes(self, symbol: str, start: date, end: date) -> dict[date, float]: ...


class YFinanceProvider:
    name = "yfinance"

    def daily_closes(self, symbol: str, start: date, end: date) -> dict[date, float]:
        import yfinance

        try:
            frame = yfinance.Ticker(symbol).history(
                start=start.isoformat(), end=(end + timedelta(days=1)).isoformat(), auto_adjust=True
            )
        except Exception as exc:  # yfinance raises a wide variety of transport errors
            raise TransientError(f"yfinance {symbol}: {exc}") from exc
        if frame.empty:
            raise TransientError(f"yfinance returned no rows for {symbol}")
        return {ts.date(): float(close) for ts, close in frame["Close"].items()}


class FixturePriceProvider:
    name = "fixture"

    def __init__(self, fixtures_dir: Path):
        self.directory = fixtures_dir / "prices"

    def daily_closes(self, symbol: str, start: date, end: date) -> dict[date, float]:
        path = self.directory / f"{symbol}.csv"
        if not path.exists():
            return {}
        with path.open() as handle:
            rows = ((date.fromisoformat(r["date"]), float(r["close"])) for r in csv.DictReader(handle))
            return {d: c for d, c in rows if start <= d <= end}
