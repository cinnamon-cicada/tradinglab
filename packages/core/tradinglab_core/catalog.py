"""Curated catalog of sources and entities in scope for the first release.

Sources mirror the Definitions section of PLAN.md. Entities are a curated list;
aliases feed entity resolution in the analysis pipeline.
"""

from dataclasses import dataclass, field

from tradinglab_core.schemas import SourceKind

REDDIT_COMMUNITIES = [
    "stocks",
    "investing",
    "wallstreetbets",
    "options",
    "DayTrading",
    "swingtrading",
    "algorithmictrading",
    "dividends",
    "Bogleheads",
]
X_HANDLES = [
    "elonmusk",
    "TheRoaringKitty",
    "BillAckman",
    "CathieDWood",
    "ARKInvest",
    "jimcramer",
    "unusual_whales",
    "DeItaone",
    "FirstSquawk",
    "zerohedge",
    "BespokeInvest",
    "LizAnnSonders",
    "charliebilello",
    "AswathDamodaran",
    "CliffordAsness",
    "jposhaughnessy",
    "elerianm",
    "StockJabber",
    "MuddyWatersResearch",
    "TheBearCave_",
    "GavinSBaker",
    "realDonaldTrump",
]


@dataclass(frozen=True)
class SourceDef:
    key: str
    kind: SourceKind
    name: str
    # Every source counts equally until weighting is validated against outcomes.
    weight: float = 1.0
    enabled: bool = True


@dataclass(frozen=True)
class EntityDef:
    id: str
    symbol: str
    name: str
    kind: str
    aliases: tuple[str, ...] = field(default_factory=tuple)
    # Ticker used for market-reaction prices; macro entities borrow a proxy instrument.
    price_symbol: str | None = None

    @property
    def market_symbol(self) -> str:
        return self.price_symbol or self.symbol


SOURCES: list[SourceDef] = [
    SourceDef("news:finnhub", SourceKind.news, "Finnhub"),
    # Fallback: ingested only when Finnhub is rate limited or unavailable.
    SourceDef("news:alphavantage", SourceKind.news, "Alpha Vantage"),
    *(
        SourceDef(f"reddit:{c.lower()}", SourceKind.reddit, f"r/{c}", enabled=False)
        for c in REDDIT_COMMUNITIES
    ),
    *(SourceDef(f"x:{h.lower()}", SourceKind.x, f"@{h}", enabled=False) for h in X_HANDLES),
]

ENTITIES: list[EntityDef] = [
    EntityDef("nvda", "NVDA", "NVIDIA", "equity", ("nvidia", "nvda", "jensen huang")),
    EntityDef("aapl", "AAPL", "Apple", "equity", ("apple", "aapl", "iphone", "tim cook")),
    EntityDef("msft", "MSFT", "Microsoft", "equity", ("microsoft", "msft", "azure", "satya nadella")),
    EntityDef("tsla", "TSLA", "Tesla", "equity", ("tesla", "tsla", "robotaxi", "cybertruck")),
    EntityDef("amzn", "AMZN", "Amazon", "equity", ("amazon", "amzn", "aws")),
    EntityDef("googl", "GOOGL", "Alphabet", "equity", ("alphabet", "google", "googl", "gemini")),
    EntityDef(
        "meta",
        "META",
        "Meta Platforms",
        "equity",
        ("meta platforms", "meta", "facebook", "instagram"),
    ),
    EntityDef("amd", "AMD", "AMD", "equity", ("amd", "advanced micro devices", "lisa su")),
    EntityDef("jpm", "JPM", "JPMorgan Chase", "equity", ("jpmorgan", "jpm", "jamie dimon")),
    EntityDef("gme", "GME", "GameStop", "equity", ("gamestop", "gme")),
    EntityDef("pltr", "PLTR", "Palantir", "equity", ("palantir", "pltr")),
    EntityDef("spy", "SPY", "S&P 500", "index", ("s&p 500", "s&p", "spx", "spy")),
    EntityDef("qqq", "QQQ", "Nasdaq 100", "index", ("nasdaq", "qqq", "nasdaq 100")),
    EntityDef(
        "tlt",
        "TLT",
        "Long Treasuries",
        "etf",
        ("treasury", "treasuries", "10-year yield", "tlt", "bond yields"),
    ),
    EntityDef("btc", "BTC-USD", "Bitcoin", "crypto", ("bitcoin", "btc")),
    EntityDef(
        "fed",
        "FOMC",
        "Federal Reserve",
        "macro",
        ("federal reserve", "the fed", "fomc", "powell", "fed"),
        price_symbol="SPY",
    ),
]

SOURCES_BY_KEY = {s.key: s for s in SOURCES}
ENTITIES_BY_ID = {e.id: e for e in ENTITIES}
