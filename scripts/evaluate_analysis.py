"""Evaluate the analysis pipeline and record the result under docs/evaluation/<version>.json.

Usage: uv run python scripts/evaluate_analysis.py [--backend lexicon|claude_cli] [--model MODEL]
"""

import argparse
import json
from pathlib import Path

from tradinglab_analysis.evaluation import evaluate
from tradinglab_analysis.sentiment import build_scorer

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--backend", default="lexicon")
parser.add_argument("--model")
args = parser.parse_args()

report = evaluate(ROOT / "tests/fixtures/evaluation/labeled.jsonl", build_scorer(args.backend, args.model))
out = ROOT / "docs" / "evaluation" / f"{report.version}.json"
previous = json.loads(out.read_text()) if out.exists() else None
out.write_text(report.to_json())
keys = ["entity_precision", "entity_recall", "sentiment_accuracy", "expected_calibration_error"]
for key in keys:
    before = f" (was {previous[key]})" if previous and previous[key] != getattr(report, key) else ""
    print(f"{key:28} {getattr(report, key)}{before}")
print(
    f"false bullish {report.sentiment_false_bullish} · false bearish {report.sentiment_false_bearish} · "
    f"missed direction {report.sentiment_missed_direction} · entity FP {report.entity_false_positives} "
    f"· entity FN {report.entity_false_negatives}"
)
print(f"wrote {out.relative_to(ROOT)}")
