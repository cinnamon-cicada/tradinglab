# Tradinglab

A research workspace that turns discussion from selected Reddit communities, X
channels, and news sources into explorable market narratives. It is an analysis aid,
not an automated trading or financial-advice system. Every aggregate signal stays
traceable to the posts or articles behind it. See [PLAN.md](PLAN.md) for the product
plan and [AGENTS.md](AGENTS.md) for architectural patterns.

## Layout

```text
apps/api        FastAPI HTTP contracts (tradinglab_api)
apps/web        Next.js Main Chart (home), Signal Board, Story Explorer, Compare,
                Research Notebook, Data Health
apps/worker     Scheduled ingestion and analysis jobs (tradinglab_worker)
packages/core   Pydantic contracts, catalog of sources/entities, settings
packages/*      analysis pipeline, source connectors, database layer
tests/          pytest suites and recorded fixtures
```

## Quick start (no services needed)

```bash
make setup
make api-fixtures   # API on :8000 serving the recorded prototype data set
make web            # http://localhost:3000
```

## With live data

Put the news API keys in `.env` (see `.env.example`). Finnhub is the primary source.
Alpha Vantage is used only when Finnhub is rate limited or failing.

```bash
cp .env.example .env   # then fill in TL_FINNHUB_API_KEY and TL_ALPHAVANTAGE_API_KEY
make services       # PostgreSQL + Redis via docker compose
uv run alembic upgrade head   # also after pulling: 0002 adds saved research snapshots
uv run tradinglab-worker run-once   # ingest, analyse, aggregate
TL_CONNECTOR_REPLAY=true uv run tradinglab-worker run-once   # same, from recorded fixtures
make api
```

Reddit communities and X accounts are off until you add their credentials
(`TL_REDDIT_CLIENT_ID`, `TL_REDDIT_CLIENT_SECRET`, `TL_X_BEARER_TOKEN`) and enable them.
Read their policy pages in `docs/source-policies/` first.

```bash
uv run tradinglab-worker sources enable reddit      # or x, or one source: reddit:stocks
```

Settings come from `TL_*` environment variables (see
`packages/core/tradinglab_core/settings.py`).

## Checks

```bash
make lint test
PLAYWRIGHT_CHROMIUM_PATH=/path/to/chrome make e2e   # optional executable override
```
