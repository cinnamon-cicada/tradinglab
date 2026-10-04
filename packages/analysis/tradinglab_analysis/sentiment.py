"""Pluggable sentiment scorers. Every score carries the scorer version that produced it."""

import hashlib
import json
import math
import re
import subprocess
from dataclasses import dataclass
from typing import Protocol

LABEL_BAND = 0.15


@dataclass(frozen=True)
class SentimentScore:
    score: float  # -1 bearish … +1 bullish
    confidence: float  # 0 … 1


def label(score: float) -> int:
    return 1 if score > LABEL_BAND else -1 if score < -LABEL_BAND else 0


class SentimentScorer(Protocol):
    version: str

    def score_batch(self, texts: list[str]) -> list[SentimentScore]: ...


LEXICON_VERSION = "lex-1"
# Market-directional vocabulary: positive means bullish for the mentioned asset.
LEXICON: dict[str, float] = {
    **dict.fromkeys(
        ["beat", "beats", "tops", "outperform", "outperforms", "record", "upgrade", "upgrades"], 0.8
    ),
    **dict.fromkeys(
        ["surge", "surges", "soar", "soars", "jump", "jumps", "rally", "rallies", "skyrocket"], 0.9
    ),
    **dict.fromkeys(["gain", "gains", "rise", "rises", "climb", "climbs", "higher", "boost", "boosts"], 0.6),
    **dict.fromkeys(
        ["strong", "strength", "accelerate", "accelerates", "wins", "win", "raise", "raises"], 0.6
    ),
    **dict.fromkeys(["bullish", "breakout", "inflows", "outstrips", "demand", "sold-out", "buying"], 0.5),
    **dict.fromkeys(["fall", "falls", "drop", "drops", "slide", "slides", "slip", "slips", "lower"], -0.6),
    **dict.fromkeys(["plunge", "plunges", "slump", "slumps", "crash", "crashes", "tumble", "tumbles"], -0.9),
    **dict.fromkeys(["miss", "misses", "downgrade", "downgrades", "cut", "cuts", "warn", "warns"], -0.7),
    **dict.fromkeys(
        ["weak", "weakness", "muted", "soft", "stall", "stalls", "slowdown", "deteriorating"], -0.6
    ),
    **dict.fromkeys(
        ["probe", "recall", "lawsuit", "fine", "fined", "outage", "scrutiny", "investigation"], -0.6
    ),
    **dict.fromkeys(
        ["bearish", "liquidated", "criticism", "selling", "breaks", "pressure", "worry", "worries"], -0.5
    ),
    **dict.fromkeys(["risk", "caution", "cautious", "delinquencies", "losses", "loss", "short-seller"], -0.4),
}
PHRASES: dict[str, float] = {
    "rate cut": 0.5,
    "rate-cut": 0.5,
    "raise targets": 0.7,
    "beat estimates": 0.8,
    "take profits": -0.3,
    "guidance cut": -0.8,
    "below support": -0.6,
    "above resistance": 0.6,
    "not in a hurry to cut": -0.6,
    "share sale": -0.6,
    "yields fall": 0.3,
    "yields surge": -0.5,
}
NEGATORS = {"not", "no", "never", "without", "isn't", "aren't", "won't", "don't", "doesn't"}
INTENSIFIERS = {"very": 1.3, "sharply": 1.4, "strongly": 1.3, "major": 1.2, "record": 1.2, "slightly": 0.6}
TOKEN = re.compile(r"[a-z][a-z'\-]*")


class LexiconScorer:
    """Deterministic, offline baseline: finance lexicon with negation and intensifiers."""

    version = LEXICON_VERSION

    def score_one(self, text: str) -> SentimentScore:
        lowered = text.lower()
        total, hits = 0.0, 0
        for phrase, value in PHRASES.items():
            if phrase in lowered:
                total += value
                hits += 1
                lowered = lowered.replace(phrase, " ")
        tokens = TOKEN.findall(lowered)
        for i, token in enumerate(tokens):
            value = LEXICON.get(token)
            if value is None:
                continue
            window = tokens[max(0, i - 3) : i]
            if any(t in NEGATORS for t in window):
                value = -value * 0.7
            if i and tokens[i - 1] in INTENSIFIERS:
                value *= INTENSIFIERS[tokens[i - 1]]
            total += value
            hits += 1
        if not hits:
            return SentimentScore(0.0, 0.35)
        score = math.tanh(total / math.sqrt(hits))
        return SentimentScore(round(score, 3), round(min(0.95, 0.45 + 0.15 * hits), 2))

    def score_batch(self, texts: list[str]) -> list[SentimentScore]:
        return [self.score_one(t) for t in texts]


CLAUDE_PROMPT = """You score market sentiment in short finance texts for research (not advice).
For each numbered text, return how bullish (+1) or bearish (-1) it is for the assets it
mentions, with 0 for neutral or off-topic, and your confidence from 0 to 1.
Reply with only a JSON array: [{"i": <number>, "sentiment": <float>, "confidence": <float>}, ...]

Texts:
"""


class ClaudeCliScorer:
    """Scores through the local ``claude`` CLI in headless print mode.

    Results are stored under a version that pins the model and prompt, so LLM output
    stays reproducible from the database even though the model is not deterministic.
    """

    def __init__(self, model: str | None = None, batch_size: int = 25, timeout: int = 180):
        self.model = model
        self.batch_size = batch_size
        self.timeout = timeout
        prompt_hash = hashlib.sha256(CLAUDE_PROMPT.encode()).hexdigest()[:8]
        self.version = f"claude-cli-{model or 'default'}-{prompt_hash}"

    def _call(self, texts: list[str]) -> list[SentimentScore]:
        body = "\n".join(f"{i}. {t.replace(chr(10), ' ')[:600]}" for i, t in enumerate(texts))
        command = ["claude", "-p", CLAUDE_PROMPT + body, "--output-format", "json"]
        if self.model:
            command += ["--model", self.model]
        done = subprocess.run(command, capture_output=True, text=True, timeout=self.timeout, check=True)
        result = json.loads(done.stdout)["result"]
        start, end = result.find("["), result.rfind("]")
        rows = {int(r["i"]): r for r in json.loads(result[start : end + 1])}
        out = []
        for i in range(len(texts)):
            row = rows.get(i)
            if row is None:
                out.append(SentimentScore(0.0, 0.0))
                continue
            score = max(-1.0, min(1.0, float(row["sentiment"])))
            out.append(
                SentimentScore(round(score, 3), round(max(0.0, min(1.0, float(row["confidence"]))), 2))
            )
        return out

    def score_batch(self, texts: list[str]) -> list[SentimentScore]:
        scores: list[SentimentScore] = []
        for start in range(0, len(texts), self.batch_size):
            scores += self._call(texts[start : start + self.batch_size])
        return scores


def build_scorer(backend: str, model: str | None = None) -> SentimentScorer:
    if backend == "claude_cli":
        return ClaudeCliScorer(model)
    return LexiconScorer()
