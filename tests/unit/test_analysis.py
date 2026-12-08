import json
import subprocess
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from tradinglab_analysis.aggregate import AnalyzedRow, balanced_sentiment, build_narratives
from tradinglab_analysis.entities import resolve
from tradinglab_analysis.evaluation import evaluate
from tradinglab_analysis.pipeline import analysis_version, analyze
from tradinglab_analysis.reaction import DaySentiment, daily_reaction, summarize
from tradinglab_analysis.sentiment import ClaudeCliScorer, LexiconScorer, label
from tradinglab_analysis.topics import assign_topics

ROOT = Path(__file__).resolve().parents[2]
LEX = LexiconScorer()


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Nvidia shares jump on demand", ["nvda"]),
        ("$TSLA calls are ripping", ["tsla"]),
        ("The best apple pie recipe", []),
        ("Apple shares slide after downgrade", ["aapl"]),
        ("Meta is a buzzword in sci-fi", []),
        ("Powell says the Fed will wait", ["fed"]),
    ],
)
def test_entity_resolution_requires_context_for_ambiguous_aliases(text, expected):
    assert [m.entity.id for m in resolve(text)] == expected


def test_lexicon_handles_negation_phrases_and_neutral_text():
    assert label(LEX.score_one("Nvidia did not miss estimates").score) == 1
    assert label(LEX.score_one("Powell is not in a hurry to cut rates").score) == -1
    neutral = LEX.score_one("JPMorgan reports next week")
    assert neutral.score == 0 and neutral.confidence < 0.5


def test_topics_and_versioned_analysis():
    assert assign_topics("Tesla faces NHTSA probe into robotaxi incidents")[:2] == ["regulation", "autonomy"]
    [result] = analyze(["Tesla deliveries beat estimates"], LEX)
    assert result.sentiment_label == 1 and result.mentions[0].entity.symbol == "TSLA"
    assert analysis_version(LEX) == "p2+lex-1"


def test_claude_cli_scorer_parses_and_pins_version(monkeypatch):
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        # First batch answers both texts (one out of range); the second batch omits its only text.
        rows = [{"i": 0, "sentiment": 0.8, "confidence": 0.9}, {"i": 1, "sentiment": -2, "confidence": 0.7}]
        reply = f"Here you go: {json.dumps(rows if len(calls) == 1 else [])}"
        return subprocess.CompletedProcess(command, 0, stdout=json.dumps({"result": reply}), stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    scorer = ClaudeCliScorer(model="sonnet", batch_size=2)
    scores = scorer.score_batch(["great quarter", "terrible guidance", "no reply for me"])
    assert [s.score for s in scores] == [0.8, -1.0, 0.0]
    assert len(calls) == 2 and calls[0][:2] == ["claude", "-p"] and "--model" in calls[0]
    assert scorer.version.startswith("claude-cli-sonnet-")


def test_daily_reaction_links_sentiment_to_close_to_close_moves():
    closes = {date(2026, 10, 1): 100.0, date(2026, 10, 2): 102.0, date(2026, 10, 5): 99.0}
    daily = {
        date(2026, 10, 2): DaySentiment(0.4, 5),  # bullish, stock up: agreement
        date(2026, 10, 3): DaySentiment(-0.5, 3),  # weekend: no return
        date(2026, 10, 5): DaySentiment(0.3, 4, {"news": 3, "reddit": 1}),  # bullish, stock down
        date(2026, 10, 1): DaySentiment(0.0, 2),  # first close has no prior: no return
    }
    history = daily_reaction("AAPL", daily, closes)
    assert [d.agreement for d in history] == [None, True, None, False]
    assert history[1].price_return == 0.02 and history[3].source_mix == {"news": 3, "reddit": 1}
    summary = summarize("AAPL", history)
    assert summary.hit_rate == 0.5 and summary.directional_days == 2


def test_next_session_horizon_pairs_text_with_the_following_move():
    closes = {date(2026, 10, 1): 100.0, date(2026, 10, 2): 102.0, date(2026, 10, 5): 99.0}
    daily = {
        date(2026, 10, 1): DaySentiment(0.4, 5),  # 10-01 -> 10-02: +2%, agreement
        date(2026, 10, 3): DaySentiment(-0.5, 3),  # weekend text -> Monday's move (10-02 -> 10-05)
        date(2026, 10, 5): DaySentiment(0.3, 4),  # no later close yet
    }
    history = daily_reaction("AAPL", daily, closes, horizon=1)
    assert [d.price_return for d in history] == [0.02, round(99 / 102 - 1, 4), None]
    assert [d.agreement for d in history] == [True, True, None]


def test_balanced_sentiment_keeps_one_kind_from_drowning_out_another():
    # 50 mildly bullish Reddit posts against two bearish news articles.
    parts = [("reddit", 0.2, 1.0)] * 50 + [("news", -0.6, 1.0)] * 2
    assert balanced_sentiment(parts) == pytest.approx((0.2 + -0.6) / 2)
    pooled = sum(w for _, w, _ in parts) / len(parts)
    assert pooled > 0.15 > balanced_sentiment(parts)


def test_aggregation_is_reproducible_and_weighted():
    now = datetime(2026, 10, 3, 12, tzinfo=UTC)

    def row(i, hours_ago, sentiment, entities, kind="news", weight=1.0):
        return AnalyzedRow(
            i,
            kind,
            weight,
            now - timedelta(hours=hours_ago),
            f"headline {i}",
            sentiment,
            label(sentiment),
            0.9,
            0.8,
            ["earnings"],
            entities,
        )

    rows = [
        row(1, 2, 0.6, ["nvda"]),
        row(2, 2.5, -0.4, ["nvda", "amd"], "reddit", 3.0),
        row(3, 30, 0.2, ["nvda"]),
    ]
    rows.append(row(4, 1, 0.9, ["amd"]))
    first, second = build_narratives(rows, now), build_narratives(list(reversed(rows)), now)
    assert [n.id for n in first] == ["amd", "nvda"]
    assert [(n.id, n.buckets) for n in first] == [(n.id, n.buckets) for n in second]
    nvda = first[1]
    assert nvda.entity_ids == ["nvda", "amd"] and nvda.item_ids == [1, 2, 3]
    hour = now.replace(minute=0) - timedelta(hours=3)
    reddit = nvda.buckets[(hour, "reddit")]
    assert reddit.weighted_sentiment == pytest.approx(-1.2) and reddit.weight_total == 3.0


def test_evaluation_report_is_recorded_for_current_version():
    """A scoring change must ship with a refreshed evaluation (scripts/evaluate_analysis.py)."""
    report = evaluate(ROOT / "tests/fixtures/evaluation/labeled.jsonl", LEX)
    recorded = ROOT / "docs" / "evaluation" / f"{report.version}.json"
    assert recorded.exists(), "run scripts/evaluate_analysis.py and commit the report"
    assert json.loads(recorded.read_text()) == json.loads(report.to_json())
    assert report.entity_precision >= 0.9 and report.entity_recall >= 0.9
    assert report.sentiment_accuracy >= 0.85
