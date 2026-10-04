"""Per-item analysis: entities, sentiment, relevance, and topics under one version string."""

from dataclasses import dataclass

from tradinglab_analysis.entities import Mention, resolve
from tradinglab_analysis.sentiment import SentimentScorer, label
from tradinglab_analysis.topics import assign_topics

# p2: analyse headline plus provider summary instead of the headline alone.
PIPELINE_VERSION = "p2"


@dataclass(frozen=True)
class ItemAnalysis:
    mentions: list[Mention]
    sentiment: float
    sentiment_label: int
    sentiment_confidence: float
    relevance: float
    confidence: float
    topics: list[str]


def analysis_version(scorer: SentimentScorer) -> str:
    return f"{PIPELINE_VERSION}+{scorer.version}"


def analyze(texts: list[str], scorer: SentimentScorer) -> list[ItemAnalysis]:
    scores = scorer.score_batch(texts)
    out = []
    for text, score in zip(texts, scores, strict=True):
        mentions = resolve(text)
        relevance = max((m.confidence for m in mentions), default=0.0)
        out.append(
            ItemAnalysis(
                mentions=mentions,
                sentiment=score.score,
                sentiment_label=label(score.score),
                sentiment_confidence=score.confidence,
                relevance=relevance,
                # Overall confidence is limited by the weaker of entity and sentiment confidence.
                confidence=round(min(score.confidence, relevance) if mentions else 0.0, 2),
                topics=assign_topics(text),
            )
        )
    return out
