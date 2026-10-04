"""Alias-table entity resolution with a confidence threshold."""

import re
from dataclasses import dataclass

from tradinglab_core.catalog import ENTITIES, EntityDef

CONFIDENCE_THRESHOLD = 0.6
# Aliases that are ordinary words or that collide with other meanings need market context.
AMBIGUOUS = {"apple", "meta", "amazon", "fed", "gemini", "treasury", "s&p", "spy", "nasdaq"}
MARKET_CONTEXT = re.compile(
    r"\b(stocks?|shares?|investors?|analysts?|earnings|revenue|profit|guidance|price target|rall(y|ies)|"
    r"market|trading|nasdaq|nyse|s&p|downgrade|upgrade|valuation|deliveries|contract|fed|yields?|"
    r"rates?|etf|inflows?|outflows?|options|calls|puts|iphone|ipad|cloud|chips?|ai)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Mention:
    entity: EntityDef
    matched_text: str
    start: int
    end: int
    confidence: float


def _alias_patterns() -> list[tuple[re.Pattern, EntityDef, str]]:
    patterns = []
    for entity in ENTITIES:
        for alias in entity.aliases:
            patterns.append(
                (re.compile(rf"(?<![\w$]){re.escape(alias)}(?!\w)", re.IGNORECASE), entity, alias)
            )
        cashtag = re.escape(entity.symbol.split("-")[0])
        patterns.append((re.compile(rf"\${cashtag}\b", re.IGNORECASE), entity, f"${entity.symbol}"))
    return patterns


PATTERNS = _alias_patterns()


def resolve(text: str, threshold: float = CONFIDENCE_THRESHOLD) -> list[Mention]:
    """Best mention per entity at or above ``threshold``."""
    has_context = bool(MARKET_CONTEXT.search(text))
    best: dict[str, Mention] = {}
    for pattern, entity, alias in PATTERNS:
        match = pattern.search(text)
        if not match:
            continue
        if alias.startswith("$"):
            confidence = 0.98
        elif alias in AMBIGUOUS:
            confidence = 0.75 if has_context else 0.3
        else:
            # Exact-case symbols ("NVDA") and multi-word names are near-certain.
            exact_symbol = match.group(0) == entity.symbol
            confidence = 0.95 if exact_symbol or " " in alias or len(alias) > 4 else 0.8
            if not has_context:
                confidence -= 0.1
        current = best.get(entity.id)
        if current is None or confidence > current.confidence:
            best[entity.id] = Mention(
                entity, match.group(0), match.start(), match.end(), round(confidence, 2)
            )
    return sorted((m for m in best.values() if m.confidence >= threshold), key=lambda m: m.start)
