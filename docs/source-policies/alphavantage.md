# Alpha Vantage NEWS_SENTIMENT (fallback news source)

- **Role:** ingested only when a Finnhub run is rate limited, backing off, or failing
  (`tradinglab_worker.jobs.ingest_news`). Otherwise it shows as `idle` in Data Health.
- **Access:** `https://www.alphavantage.co/query?function=NEWS_SENTIMENT`. Needs an API
  key in `TL_ALPHAVANTAGE_API_KEY`. The key must go in the query string, so the worker
  suppresses httpx request logging.
- **Terms:** check Alpha Vantage's current terms before enabling. Articles remain the
  property of their publishers.
- **Stored fields:** canonical URL, title, summary, publisher, publish time, and Alpha
  Vantage's topics and sentiment scores in `raw`. Those scores are kept for comparison
  only. Our own versioned scorer produces the stored sentiment.
- **Rate limits:** the free tier is about 25 requests per day. Each run makes one
  request covering everything since the cursor (up to 1,000 articles). Quota messages
  arrive in an HTTP 200 body (`Information`/`Note`). They map to
  `RateLimitedError` with a 1-hour backoff.
- **Cursor:** publish time of the newest article stored, re-read with a 30-minute overlap.
- **Cross-source dedup:** an article whose canonical URL Finnhub already stored is
  skipped, so the fallback never double-counts.
- **Offline development:** `TL_CONNECTOR_REPLAY=true` serves
  `tests/fixtures/alphavantage/news_sentiment.json`.
