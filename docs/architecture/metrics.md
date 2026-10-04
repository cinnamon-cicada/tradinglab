# Metric definitions

Every number on the Signal Board and in the Story Explorer is derived from stored
`MetricBucket` rows (hourly, per narrative and source kind). Those rows are in turn
derived from versioned `AnalysisResult`s, so every metric can be traced to its items
through `/api/narratives/{id}/evidence`.

| Metric | Definition |
| --- | --- |
| Attention | Items in the selected window (24h / 7d / 30d). |
| Velocity | `attention / prior-window attention − 1`. Shown as +100% when the prior window was empty. |
| Sentiment | Source-weighted mean item sentiment in the window, from −1 to +1. All source weights are 1.0 until weighting is validated. |
| Sentiment shift | Window sentiment minus prior-window sentiment. Ranking by shift uses its absolute value. |
| Source diversity | Distinct origins in the window. A news publisher domain counts as its own origin. Reddit communities and X accounts count as theirs. |
| Daily signal | Window sentiment as one integer: +1 bullish (> 0.15), −1 bearish (< −0.15), otherwise 0. |
| Confidence | Mean analysis confidence (the lower of entity and sentiment confidence per item), scaled down when the window has fewer than 5 items. |
| Baseline | Mean hourly attention and sentiment before the window, since the narrative was first seen. |

## Data-quality flags

- `stale`: nothing new for longer than `TL_STALE_AFTER_MINUTES` (default 180).
- `partial`: an enabled source is degraded or down, so the window may be missing data.
  An idle fallback source does not count.
- `low_confidence`: confidence below 0.5.

## Sentiment vs. market reaction (PLAN §1.3)

For each UTC day, the narrative's item sentiment is consolidated into a weighted mean
and then into the daily signal integer. Each day is paired with the lead entity's
close-to-close return. Macro entities use a proxy instrument, for example FOMC → SPY.
A day *agrees* when a non-neutral signal points the same way as the move. Neutral
days, and days with no return (weekends, holidays, the first close), get no verdict.
The summary reports the hit rate over directional days and the Pearson correlation
between daily score and same-day return. These figures are descriptive. Validating
them as predictive (next-day returns, controls, significance) is a separate research
step.
