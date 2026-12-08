# Architecture overview

```text
scheduler ──enqueue──▶ Redis/RQ ──▶ worker jobs
                                     │ ingest_news    (Finnhub, Alpha Vantage fallback)
                                     │ ingest_social  (each Reddit community / X account alone)
                                     │   └ ingest_source (adapter → ContentItemIn → upsert)
                                     │ analyze        (entities, sentiment, topics; versioned)
                                     │ aggregate      (narratives, hourly MetricBuckets)
                                     │ prices         (daily closes for reaction analysis)
                                     ▼
                                 PostgreSQL ◀── repositories ◀── DatabaseStore ◀── FastAPI ◀── Next.js
                                                                 FixtureStore  ◀──┘ (fixture mode)
```

- **Contracts** live in `packages/core/tradinglab_core/schemas.py`. The API publishes
  them as OpenAPI (`apps/api/openapi.json`), and the web app generates
  `src/lib/api-types.ts` from that file (`make openapi`). Provider payloads never
  reach the API.
- **Stores.** The API reads only through the `ResearchStore` protocol.
  `FixtureStore` serves the deterministic prototype data set (`TL_DATA_MODE=fixtures`)
  for design work and browser tests. `DatabaseStore` serves ingested data. Ranking,
  filtering, pagination, and day roll-ups are shared, so both stores return identical shapes.
- **Notebook.** `POST /api/snapshots` captures the chosen narratives (detail, metrics,
  and the 10 newest evidence items each) with the reader's thesis and invalidation
  condition. `GET /api/snapshots/{id}/export` returns a Markdown report. Fixture mode
  keeps snapshots in memory; database mode stores them in `research_snapshots`. There
  is no authentication: the first release is single-user and local (PLAN §8, Slice 6).
- **Repositories** are the only modules that issue SQL.
- **Time.** Everything is stored as UTC `timestamptz`, and API timestamps carry offsets.
