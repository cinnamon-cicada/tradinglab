# GDELT DOC 2.0

- **Access:** public, unauthenticated `https://api.gdeltproject.org/api/v2/doc/doc`
  in `artlist` mode with JSON output. No credentials.
- **Terms:** GDELT data is free to use with attribution to the GDELT Project. Linked
  articles remain the property of their publishers, so only metadata is stored.
- **Stored fields:** canonical URL, headline, publisher domain, language, source
  country, and GDELT `seendate`. The headline is the only analysed text. Article
  bodies are never fetched.
- **Retention:** metadata is kept for the research window (default 90 days, enforced
  by the Slice 7 retention job). Re-fetching the same URL updates the stored row.
- **Deletion and edits:** GDELT does not signal deletions. A changed headline for an
  already-seen URL is detected by content hash. The row is updated and re-analysed.
- **Rate limits:** about one request per 5 seconds. GDELT replies with a plain-text
  "Please limit requests…" body, which the adapter maps to `RateLimitedError(5s)`.
  Retries use exponential backoff (3 attempts). Repeated failures put the source into
  backoff, which Data Health shows.
- **Cursor:** the newest `seendate` processed. Each request covers
  `[cursor - 15 min, now]`, sorted oldest first, capped at 250 records. A full page
  triggers another page in the same run. The 15-minute overlap catches late-indexed
  articles, and upserts on `(source, sha1(canonical URL))` make the overlap idempotent.
- **Canonicalisation:** lower-cased scheme/host, no fragment, no trailing slash,
  tracking parameters (`utm_*`, `fbclid`, `gclid`, …) removed, so syndicated copies collapse.
- **Offline development:** `TL_CONNECTOR_REPLAY=true` serves
  `tests/fixtures/gdelt/artlist.json` through an `httpx.MockTransport` that applies
  GDELT's time-window filtering.
