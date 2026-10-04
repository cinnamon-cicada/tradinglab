"""Keyword topic assignment. Deliberately simple and explainable for the baseline."""

import re

TOPICS: dict[str, tuple[str, ...]] = {
    "earnings": (
        "earnings",
        "beat estimates",
        "beats estimates",
        "profit",
        "revenue",
        "guidance",
        "tops estimates",
    ),
    "ai capex": ("ai chip", "accelerator", "data-center", "data center", "blackwell", "ai spending", "gpu"),
    "supply chain": ("supplier", "supply", "capacity", "orders", "shortage"),
    "regulation": (
        "probe",
        "regulator",
        "nhtsa",
        "sec ",
        "antitrust",
        "fine",
        "lawsuit",
        "recall",
        "scrutiny",
    ),
    "rates": ("rate cut", "rate hike", "rates", "fed", "fomc", "powell", "yields", "treasur"),
    "macro": ("payrolls", "jobs report", "inflation", "gdp", "unemployment"),
    "credit": ("credit", "delinquenc", "default", "loan"),
    "crypto": ("bitcoin", "crypto", "btc", "ether"),
    "flows": ("inflows", "outflows", "etf"),
    "options flow": ("options", "calls", "puts", "gamma"),
    "consumer": ("iphone", "consumer", "sales", "prime day", "demand appears"),
    "cloud": ("cloud", "azure", "aws"),
    "autonomy": ("robotaxi", "self-driving", "autonomous", "fsd"),
    "valuation": ("valuation", "short-seller", "short seller", "overvalued", "price target", "targets"),
    "market structure": ("record high", "s&p 500", "nasdaq", "rally broadens", "stocks mixed"),
}
_PATTERNS = {
    topic: re.compile("|".join(re.escape(k) for k in keys), re.IGNORECASE) for topic, keys in TOPICS.items()
}


def assign_topics(text: str, limit: int = 3) -> list[str]:
    hits = [(len(p.findall(text)), topic) for topic, p in _PATTERNS.items()]
    return [topic for count, topic in sorted(hits, key=lambda h: -h[0]) if count][:limit]
