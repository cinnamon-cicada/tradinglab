# Finnhub (primary news source)

- **Access:** `https://finnhub.io/api/v1`, using `/company-news` per curated US equity
  and `/news` for the `general` and `crypto` categories. Needs an API key in
  `TL_FINNHUB_API_KEY`. It is sent as the `X-Finnhub-Token` header, so it never shows up
  in URLs or logs.
- **Terms:** check Finnhub's current terms before enabling, including the free-tier
  personal/non-commercial clauses and attribution. Articles remain the property of
  their publishers.
- **Stored fields:** canonical URL, headline, the provider's summary paragraph,
  publisher name, publish time, and Finnhub's id/category/related tickers in `raw`.
  Full article bodies are never fetched.
- **Retention:** 90 days by default (Slice 7 retention job).
- **Edits and deletion:** a changed headline or summary for a known URL is detected by
  content hash. The row is updated and re-analysed. Finnhub does not signal deletions.
- **Rate limits:** the free tier is about 60 calls per minute. One sweep is 13 requests
  (11 equities plus 2 categories). Each request is a separate page, committed as it
  arrives. On HTTP 429 the sweep stops, the cursor keeps the request it stopped at, and
  the source backs off. That run then falls back to Alpha Vantage.
- **Cursor:** JSON `{"since", "i", "newest"}`. `i` is the next request in the sweep.
  When a sweep completes, the next one starts from the newest article seen. Company
  news is filtered by calendar day, so a 1-hour overlap is re-read, and URL dedup keeps
  that idempotent.
- **Offline development:** `TL_CONNECTOR_REPLAY=true` serves `tests/fixtures/finnhub/news.json`.
