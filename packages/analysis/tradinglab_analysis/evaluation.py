"""Quality measurement against the labelled evaluation dataset.

Run before merging any scoring change: ``uv run python scripts/evaluate_analysis.py``.
"""

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from tradinglab_analysis.pipeline import analysis_version, analyze
from tradinglab_analysis.sentiment import SentimentScorer


@dataclass
class EvaluationReport:
    version: str
    examples: int
    entity_true_positives: int
    entity_false_positives: int
    entity_false_negatives: int
    entity_precision: float
    entity_recall: float
    sentiment_accuracy: float
    sentiment_false_bullish: int
    sentiment_false_bearish: int
    sentiment_missed_direction: int
    calibration: list[dict]
    expected_calibration_error: float
    failures: list[dict]

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2) + "\n"


def evaluate(dataset: Path, scorer: SentimentScorer) -> EvaluationReport:
    examples = [json.loads(line) for line in dataset.read_text().splitlines() if line.strip()]
    results = analyze([e["text"] for e in examples], scorer)
    tp = fp = fn = correct = false_bull = false_bear = missed = 0
    bins: list[list[tuple[float, bool]]] = [[] for _ in range(5)]
    failures = []
    for example, result in zip(examples, results, strict=True):
        expected, found = set(example["entities"]), {m.entity.id for m in result.mentions}
        tp += len(expected & found)
        fp += len(found - expected)
        fn += len(expected - found)
        ok = result.sentiment_label == example["sentiment"]
        correct += ok
        if not ok:
            if result.sentiment_label > 0:
                false_bull += 1
            elif result.sentiment_label < 0:
                false_bear += 1
            else:
                missed += 1
        bins[min(4, int(result.sentiment_confidence * 5))].append((result.sentiment_confidence, ok))
        if not ok or expected != found:
            failures.append(
                {
                    "text": example["text"],
                    "expected_entities": sorted(expected),
                    "found_entities": sorted(found),
                    "expected_sentiment": example["sentiment"],
                    "sentiment": result.sentiment,
                }
            )
    calibration, ece = [], 0.0
    for i, group in enumerate(bins):
        if not group:
            continue
        confidence = sum(c for c, _ in group) / len(group)
        accuracy = sum(ok for _, ok in group) / len(group)
        ece += len(group) / len(examples) * abs(confidence - accuracy)
        calibration.append(
            {
                "bin": f"{i / 5:.1f}-{(i + 1) / 5:.1f}",
                "n": len(group),
                "confidence": round(confidence, 3),
                "accuracy": round(accuracy, 3),
            }
        )
    return EvaluationReport(
        version=analysis_version(scorer),
        examples=len(examples),
        entity_true_positives=tp,
        entity_false_positives=fp,
        entity_false_negatives=fn,
        entity_precision=round(tp / (tp + fp), 3) if tp + fp else 1.0,
        entity_recall=round(tp / (tp + fn), 3) if tp + fn else 1.0,
        sentiment_accuracy=round(correct / len(examples), 3),
        sentiment_false_bullish=false_bull,
        sentiment_false_bearish=false_bear,
        sentiment_missed_direction=missed,
        calibration=calibration,
        expected_calibration_error=round(ece, 3),
        failures=failures,
    )
