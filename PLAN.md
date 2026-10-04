# Trading Signal Analysis Site Plan

## 1. Product direction

Build a research workspace that turns discussion from selected Reddit communities,
X channels, and news sources into explorable market narratives. The first version
should help a user answer three questions quickly:

1. What topics, companies, and assets are gaining attention?
2. How are sentiment and discussion velocity changing?
3. How did the market react post-sentiment?
    1.  How do you link an event to a reaction?

        On an industry level, consolidate text sentiment into a single integer indicating bullish or bearish. Every instance of calculated text sentiment should be associated with a particular date. Does the text predict a fall for the selected day? Does it say rise?

        Then, for each day, calculate the relationship between text_sentiment and stock_motion. 

The site is an analysis aid, not an automated trading or financial-advice system.
Every aggregate signal should remain traceable to its underlying posts or articles.

## Definitions

Industries are:
- s

Sources are:
- Reddit Communities: r/stocks, r/investing, r/wallstreetbets, r/options, r/DayTrading, r/swingtrading, r/algorithmictrading, r/dividends, r/Bogleheads
- X: @elonmusk, @TheRoaringKitty, @BillAckman, @CathieDWood, @ARKInvest, @jimcramer, @unusual_whales, @DeItaone, @FirstSquawk, @zerohedge, @BespokeInvest, @LizAnnSonders, @charliebilello, @AswathDamodaran, @CliffordAsness, @jposhaughnessy, @elerianm, @StockJabber, @MuddyWatersResearch, @TheBearCave_, @GavinSBaker, @realDonaldTrump
- News articles: Finnhub (primary), Alpha Vantage (fallback when Finnhub is rate limited or unavailable)


THINKING....
Should each source be weighted? Should Trump, say, weigh more than Michael Burry?


## 2. Recommended stack

### Backend

- Python 3.12 and FastAPI for typed HTTP APIs, validation, and asynchronous I/O.
- Pydantic models for source-neutral records and API contracts.
- PostgreSQL for normalized source data, entities, metrics, and saved research.
- SQLAlchemy plus Alembic for persistence and schema migrations.
- Redis plus a Python worker queue for scheduled fetching and analysis jobs.
- pytest for unit, integration, and contract tests.

### Frontend

- Next.js with TypeScript and React for the application shell and interactive views.
- Tailwind CSS with design tokens for a compact, consistent visual system.
- TanStack Query for server state and caching.
- Apache ECharts for time-series, relationship, and sentiment visualizations.
- Playwright for critical browser workflows.

Keep the Python API and frontend as separate applications in one repository. This
allows analysis jobs to grow without coupling them to page rendering, while retaining
a straightforward local development workflow.

## 3. Experience and visual language

Aim for an editorial market-intelligence desk rather than a conventional admin
dashboard. The experience should feel energetic, sharp, and exploratory, but not cute.

- Use a near-black or deep ink background, warm off-white text, and one vivid signal
  color such as electric amber or acid green. Reserve red and green for data meaning.
- Pair a restrained sans-serif interface face with a monospace face for prices,
  timestamps, and source labels.
- Use strong type scale, thin grid lines, subtle texture, and generous spacing instead
  of rounded pastel cards, mascots, or playful illustrations.
- Add purposeful motion: live-pulse indicators, animated chart transitions, expanding
  evidence drawers, and a scrubber that reveals how a narrative developed over time.
- Respect reduced-motion preferences and preserve keyboard access throughout.

### Primary interaction model

The home screen is a **Signal Board**: a ranked stream of emerging narratives. Each
narrative combines attention velocity, sentiment movement, source diversity, related
assets, and freshness. Selecting one opens a **Story Explorer** with synchronized
charts, source excerpts, entity links, and a time scrubber. Users can pin narratives
to a comparison tray and save annotated snapshots to a research notebook.

## 4. Information architecture

### Signal Board

- Rank narratives by configurable metrics rather than presenting an unexplained score.
- Filter by time range, asset, source, community/channel, language, and minimum source
  diversity.
- Switch between a compact list, a momentum-versus-sentiment map, and a timeline.
- Clearly label stale data, partial ingestion, and low-confidence results.

### Story Explorer

- Show attention volume, velocity, sentiment distribution, and source mix over time.
- Display representative evidence beside the chart at the selected point in time.
- Highlight named entities and connect aliases to canonical tickers or assets.
- Let users compare the current narrative with its historical baseline.
- Provide links to original permitted source content and preserve provenance.

### Compare

- Compare up to four narratives or assets across the same time range.
- Normalize metrics where raw source volumes differ substantially.
- Allow synchronized hover and time-window selection across charts.

### Research Notebook

- Save a snapshot of selected metrics, filters, and source evidence.
- Add a thesis, invalidation condition, and free-form notes.
- Export a compact report without implying a trade recommendation.

### Data Health

- Show last successful fetch, lag, errors, rate-limit state, and coverage per source.
- Make degraded or missing inputs visible wherever derived metrics appear.

## 5. Data and analysis architecture

Use a source-adapter pattern. Each adapter converts provider-specific responses into a
shared `ContentItem` model, while retaining the original provider identifier and raw
payload needed for audit and reprocessing.

Core record types:

- `Source`: provider, community/channel/feed, access method, and status.
- `ContentItem`: canonical URL, author reference, timestamps, text, engagement, and
  provenance metadata.
- `EntityMention`: normalized entity, ticker/asset mapping, span, and confidence.
- `AnalysisResult`: model/rule version, sentiment, topics, relevance, and confidence.
- `Narrative`: a time-bounded cluster of related content and entities.
- `MetricBucket`: reproducible aggregates by narrative, source, and time window.
- `ResearchSnapshot`: saved filters, metrics, evidence references, and user notes.

### Ingestion flow

1. A scheduler enqueues source-specific fetch jobs.
2. Adapters fetch through approved APIs, feeds, or licensed providers and store cursors.
3. The pipeline validates, normalizes, deduplicates, and records provenance.
4. Analysis jobs extract entities, score sentiment/relevance, and cluster narratives.
5. Aggregation jobs produce query-friendly metric buckets.
6. The API serves aggregates first and fetches detailed evidence on demand.

Design for idempotency: a repeated fetch must update an existing source item rather
than create a duplicate. Store UTC internally, capture edit/deletion state, and attach
an algorithm version to every derived value so results can be reproduced.

### Source-specific boundaries

- Create separate Reddit, X, and news adapters behind one protocol.
- Prefer official APIs, RSS/Atom, and licensed feeds. Review current terms, retention
  requirements, redistribution rights, and rate limits before enabling any connector.
- Make source credentials optional in local development and supply recorded fixtures.
- Store excerpts or metadata instead of full content when provider terms require it.
- Treat authors and handles as source metadata; avoid building individual-level
  profiles in the initial product.

## 6. API surface for the first version

- `GET /api/signals` returns ranked narratives and filter metadata.
- `GET /api/narratives/{id}` returns the narrative summary and current metrics.
- `GET /api/narratives/{id}/timeline` returns bucketed time-series data.
- `GET /api/narratives/{id}/evidence` returns paginated source evidence.
- `GET /api/entities/search` resolves names and symbols for filters.
- `GET /api/sources/health` returns ingestion freshness and degraded states.
- `POST /api/snapshots` and `GET /api/snapshots/{id}` manage research snapshots.

Use cursor pagination, explicit time-zone-aware timestamps, stable error envelopes, and
OpenAPI-generated client types. Avoid exposing provider payload shapes to the frontend.

## 7. Repository shape

```text
tradinglab/
  apps/
    api/                 # FastAPI application and HTTP contracts
    web/                 # Next.js application
    worker/              # scheduled ingestion and analysis workers
  packages/
    analysis/            # source-neutral Python analysis pipeline
    connectors/          # Reddit, X, and news adapters
    database/            # models, repositories, and migrations
  tests/
    fixtures/            # sanitized, recorded provider responses
    integration/
  docs/
    architecture/
    source-policies/
  docker-compose.yml     # local PostgreSQL and Redis
```

The source-adapter and versioned-analysis patterns are new architectural decisions.
When implementation begins, add them to the architectural patterns section of
`AGENTS.md` as required by the project guidance.

## 8. Delivery plan

Each numbered slice should be implemented, tested, documented, and committed as a
notable feature before starting the next slice.

### Slice 1: Foundation and visual prototype

- Scaffold FastAPI, Next.js, PostgreSQL, Redis, linting, tests, and local startup.
- Define shared design tokens and build the responsive application shell.
- Prototype the Signal Board and Story Explorer with realistic fixture data.
- Validate desktop, tablet, keyboard, reduced-motion, loading, empty, and error states.

**Exit criterion:** the interactive design can be evaluated end-to-end without live
data, and the API/web contract is represented by typed fixtures.

### Slice 2: Canonical data model and one connector

- Implement database migrations, repository boundaries, and the source adapter
  protocol.
- Add one low-risk connector, preferably an approved news RSS/API source, including
  cursoring, deduplication, retry behavior, and recorded test fixtures.
- Build Data Health so ingestion behavior is observable from the beginning.

**Exit criterion:** a repeatable job ingests one real source idempotently and exposes
its freshness and errors.

### Slice 3: Analysis pipeline

- Implement ticker/entity resolution with an alias table and confidence threshold.
- Add baseline sentiment, relevance, topic assignment, and time-bucket aggregation.
- Record analysis version and confidence for every output.
- Create an evaluation dataset with expected entities, sentiment ranges, and irrelevant
  examples before tuning scores.

**Exit criterion:** fixture and live items produce reproducible narrative metrics with
measured quality and traceable evidence.

### Slice 4: Live Signal Board and Story Explorer

- Replace frontend fixtures with typed API queries.
- Add filters, URL-addressable state, caching, pagination, and degraded-data notices.
- Implement synchronized charts, evidence selection, and the narrative time scrubber.

**Exit criterion:** a user can move from a ranked signal to the exact source evidence
behind changes in its metrics.

### Slice 5: Reddit and X connectors

- Add each connector separately only after its access and storage rules are documented.
- Implement independent quotas, backoff, checkpoints, and health reporting.
- Re-evaluate cross-source normalization so higher-volume sources do not dominate.

**Exit criterion:** each source can fail or be disabled without breaking the rest of
the product, and source mixes are transparent in every signal.

### Slice 6: Compare and Research Notebook

- Add synchronized multi-narrative comparison.
- Add saved snapshots, thesis notes, invalidation conditions, and export.
- Add basic authentication only when saved research needs multiple-user isolation.

**Exit criterion:** a user can preserve and revisit the evidence and state behind a
research hypothesis.

### Slice 7: Hardening and deployment

- Add structured logs, metrics, job tracing, backups, retention jobs, and alerting.
- Add request throttling, secret management, content sanitization, and dependency
  scanning.
- Load-test ingestion bursts and the main timeline queries.
- Document restoration, connector shutdown, data deletion, and algorithm rollback.

**Exit criterion:** the application has a tested deployment and recovery path, visible
data freshness, and documented operational limits.

## 9. Testing and quality gates

- Unit-test normalization, deduplication, entity mapping, scoring, and aggregation.
- Contract-test every connector with recorded fixtures and malformed/rate-limited cases.
- Integration-test database migrations, worker retries, and API pagination.
- Use visual regression tests for the two main screens and accessibility checks for
  keyboard flow, contrast, focus, and reduced motion.
- Use end-to-end tests for filtering a signal, inspecting evidence, comparing items,
  and saving a snapshot.
- Never merge a scoring change without running the evaluation dataset and recording
  changes in false positives, false negatives, and calibration.

## 10. Decisions to make before live ingestion

- Which communities, channels, publishers, markets, languages, and time horizon are in
  scope for the first research question?
- Is the first release single-user/local, private multi-user, or public?
- Which official or licensed access methods are available for Reddit, X, and news?
- What content may be stored, for how long, and what must be deleted or refreshed?
- Is entity-level sentiment sufficient, or is event classification needed immediately?
- What latency is useful: near-real-time, every few minutes, hourly, or daily?
- Which metrics are descriptive, and which—if any—will be validated against subsequent
  market behavior?

The safest MVP scope is one market, one news connector, a curated entity list, hourly
updates, the Signal Board, and the Story Explorer. That is enough to validate whether
the interaction and analysis are useful before paying the complexity and compliance
cost of broad social ingestion.
