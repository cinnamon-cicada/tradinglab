# Project Guidance

## Purpose and architecture

A place to experiment with, and validate, approaches to trading.

## Development workflow

- Add and commit every notable feature included in a plan.

## Architectural patterns

- If a new architectural pattern is introduced, explicitly document it in this section.
- Prefer to use existing functionality, rather than create entirely new functions or classes
- Avoid one-line functions
- **Source adapters.** Every provider sits behind the `SourceAdapter` protocol
  (`packages/connectors/tradinglab_connectors/base.py`). It returns source-neutral
  `ContentItemIn` records and a resume cursor. Adapters raise only
  `TransientError`/`RateLimitedError`/`PermanentError`. Retries and backoff live in
  `with_retries` and the ingest job, not in adapters. A source is enabled only after
  its page exists under `docs/source-policies/`.
- **Idempotent ingestion.** Content is upserted on `(source_id, external_id)` with a
  content hash, so re-fetching never duplicates and a changed item is updated in place.
  An article already stored from another source (same canonical URL) is skipped.
- **Primary/fallback sources.** News is ingested through `ingest_news`. Finnhub is the
  primary source. Alpha Vantage runs only when Finnhub's report is not `ok`
  (rate limited, backing off, failing). Each stays a separate source, so provenance
  and health stay per-provider.
- **One source per community/account.** Each Reddit community and X account is its
  own source with its own cursor, backoff, and health. `ingest_social` runs them
  independently; when one is rate limited, the rest of that provider wait for the next
  run, because the quota is shared. Social sources ship disabled and are turned on with
  `tradinglab-worker sources enable`.
- **Kind-balanced sentiment.** Combine sentiment across source kinds with
  `balanced_sentiment`, never by pooling items, so high-volume social sources cannot
  drown out news. Report `source_mix` beside any combined signal.
- **Read stores.** The API reads only through the `ResearchStore` protocol
  (`apps/api/tradinglab_api/store.py`): `FixtureStore` for the prototype data set and
  `DatabaseStore` for ingested data. Shared ranking/filtering/pagination keeps them identical.
- **Research notebook.** Saved snapshots go through the `NotebookStore` protocol
  (`apps/api/tradinglab_api/notebook.py`): `MemoryNotebook` in fixture mode (lasts for the
  API process) and `DatabaseNotebook` for PostgreSQL. A snapshot is captured from the read
  store at save time and stored whole as the `ResearchSnapshot` contract, so it survives
  narrative rebuilds. Only the title, thesis, invalidation, and notes are editable later.
- **Comparison tray.** Pinned narratives live in localStorage (`src/lib/compareTray.ts`),
  shared by every component through `useSyncExternalStore`. The Compare page's own state
  is in the URL, so a comparison can be shared as a link.
- **Repositories.** SQL lives only in `packages/database/tradinglab_database/repositories.py`.
- **Versioned analysis.** Every derived value (`AnalysisResult`, `EntityMention`,
  `MetricBucket`) stores `analysis_version = "<pipeline>+<scorer>"`. Bump
  `PIPELINE_VERSION` or the scorer version when outputs change. Aggregation is rebuilt
  from stored results, so it is reproducible.
- **Pluggable sentiment scorers.** Scorers implement `SentimentScorer.score_batch`
  (`packages/analysis/tradinglab_analysis/sentiment.py`). `LexiconScorer` is the
  deterministic default. `ClaudeCliScorer` shells out to `claude -p` and pins the model
  and prompt hash in its version.
- **Evaluation gate.** Never merge a scoring change without running
  `scripts/evaluate_analysis.py` and committing the report under `docs/evaluation/`.
- **Contract-first web client.** Pydantic schemas in `tradinglab_core.schemas` are the
  contract. After changing them, run `make openapi` to regenerate the TypeScript types.

## Style guide
