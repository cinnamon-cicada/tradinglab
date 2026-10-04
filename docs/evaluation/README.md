# Analysis evaluation

Pipeline `p2` analyses each item's headline plus the provider's summary (`p1` used
headlines only).

`tests/fixtures/evaluation/labeled.jsonl` holds 45 hand-labelled headlines and posts.
Each has its expected entities and a sentiment label (-1, 0, +1). Off-topic and
ambiguous examples ("apple pie", "Amazon rainforest", "Meta" as a word) are included
to measure false positives. The dataset was written before any scores were tuned.

Run the evaluation after any change to entity resolution, the lexicon, topics, or a
scorer. Commit the JSON it writes:

```bash
uv run python scripts/evaluate_analysis.py                         # lexicon (default)
uv run python scripts/evaluate_analysis.py --backend claude_cli    # local `claude -p`
```

The script prints how each headline metric changed, and the JSON keeps the false
positives, false negatives, calibration bins, and failing examples.
`tests/unit/test_analysis.py` fails if the recorded lexicon report is stale.

| Version | Entity P / R | Sentiment acc. | False bull / bear / missed | ECE |
| --- | --- | --- | --- | --- |
| `p2+lex-1` | 1.00 / 0.98 | 0.91 | 1 / 1 / 2 | 0.24 |
| `p2+claude-cli-default-5cf75ba0` | 1.00 / 0.98 | 1.00 | 0 / 0 / 0 | 0.20 |

The lexicon baseline is deterministic and offline, so tests and fixtures use it. The
Claude CLI scorer is more accurate, but it costs a model call per batch of 25 items.
Select it with `TL_SENTIMENT_BACKEND=claude_cli` (optionally `TL_CLAUDE_CLI_MODEL`).
Its results are stored under their own version, so the two never mix in one metric.
