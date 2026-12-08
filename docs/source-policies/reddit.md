# Reddit communities

Communities: r/stocks, r/investing, r/wallstreetbets, r/options, r/DayTrading,
r/swingtrading, r/algorithmictrading, r/dividends, r/Bogleheads (see
`tradinglab_core.catalog.REDDIT_COMMUNITIES`). Each community is a separate source
(`reddit:<community>`) with its own cursor, backoff, and Data Health row.

- **Access:** the official Data API at `https://oauth.reddit.com`, using app-only OAuth
  (`client_credentials` grant against `https://www.reddit.com/api/v1/access_token`).
  Needs a registered app: `TL_REDDIT_CLIENT_ID` and `TL_REDDIT_CLIENT_SECRET`. Requests
  carry a descriptive `User-Agent`. The unauthenticated `.json` endpoints and scraping
  are not used.
- **Terms:** Reddit's Developer Terms and Data API Terms apply, along with the
  Responsible Builder Policy. Check them, and whether your use needs Reddit's approval
  for commercial use, before enabling. Do not use the data to train models without
  permission. Posts belong to their authors. Show attribution (community, link to the
  original) wherever an excerpt appears; the Story Explorer's evidence links do.
- **Stored fields:** the permalink, title, up to 4,000 characters of self-text, author
  name, post time, edit time, and score/comment counts. `raw` keeps the post id,
  community, flair, outbound link, and upvote ratio. Comments, images, and user
  profiles are not read.
- **Retention:** 30 days by default (Slice 7 retention job), shorter than news because
  posts are personal content.
- **Edits and deletion:** each sweep re-reads the last 6 hours of posts. An edited post
  changes its content hash and is updated and re-analysed in place. A post whose body
  or author is `[deleted]`/`[removed]`, or that has a `removed_by_category`, is stored
  as an empty, `deleted` row: title, author, and text are dropped, and it leaves every
  analysis and aggregate. Deletions older than the overlap are not detected yet. The Slice 7
  retention job (not built yet) is to re-check stored ids through `/api/info` and purge them.
- **Rate limits:** about 100 queries per minute per OAuth client, shared by every
  community. `x-ratelimit-remaining` is stored and shown in Data Health. On HTTP 429
  the community backs off for `x-ratelimit-reset` seconds, and the rest of Reddit is
  deferred to the next run (`ingest_social`). X and news are unaffected.
- **Cursor:** JSON `{"since", "after", "newest"}`. A sweep walks `/r/<community>/new`
  from the newest post back to `since` minus the 6-hour overlap, 100 posts a page.
  `after` is Reddit's listing token for the next page of a sweep in progress, so an
  interrupted sweep resumes where it stopped. A completed sweep's newest post becomes
  the next `since`. The first sweep looks back 2 days.
- **Enabling:** communities ship disabled. Turn them on once credentials are set:
  `uv run tradinglab-worker sources enable reddit` (or one, e.g. `reddit:stocks`).
- **Offline development:** `TL_CONNECTOR_REPLAY=true` serves the synthetic listings in
  `tests/fixtures/reddit/new.json`, three posts per page.
