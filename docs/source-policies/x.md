# X accounts

Accounts: see `tradinglab_core.catalog.X_HANDLES`. Each account is a separate source
(`x:<handle>`) with its own cursor, backoff, and Data Health row.

- **Access:** the official X API v2. `GET /2/users/by/username/:username` once per
  account (the id is kept in the cursor), then `GET /2/users/:id/tweets` with
  `exclude=retweets`. Needs an app bearer token: `TL_X_BEARER_TOKEN`. Scraping and
  third-party mirrors are not used.
- **Terms:** the X Developer Agreement and Policy apply. Reading timelines requires a
  paid access tier, and each tier caps monthly reads, so check what your tier allows
  before enabling all accounts. Display rules require attribution to the account and a
  link to the post; the evidence drawer shows `@handle` and links to it. Do not use the
  content to train models.
- **Stored fields:** the post URL, text, `@handle`, post time, edit time, language, and
  like/repost/reply counts. `raw` keeps the current version id and the edit history.
  Media, replies to the account, and user profiles are not read.
- **Retention:** 30 days by default (Slice 7 retention job).
- **Edits:** X gives an edited post a new id and lists every version in
  `edit_history_tweet_ids`. The first id is the external id, so an edit updates the
  stored post in place (new text, `edited_at` set) and it is re-analysed. The original
  post time is recovered from the id.
- **Deletion:** the timeline endpoint does not report deletions. The Developer
  Agreement requires removing content that was deleted on X. The Slice 7 retention job
  (not built yet) is to re-check stored ids through the batch compliance endpoint and
  purge any that are gone. Until it exists, a deleted post stays stored. Do not enable
  X for anything beyond local research before that job runs.
- **Rate limits:** per-endpoint 15-minute windows plus the tier's monthly cap.
  `x-rate-limit-remaining` is stored and shown in Data Health. On HTTP 429 the account
  backs off until `x-rate-limit-reset`, and the rest of X is deferred to the next run.
  Reddit and news are unaffected.
- **Cursor:** JSON `{"uid", "since_id", "token", "newest_id"}`. A sweep pages from the
  newest post back to `since_id`; `token` resumes an interrupted sweep. A completed
  sweep's newest id becomes the next `since_id`, so nothing is fetched twice. The
  first sweep looks back 7 days.
- **Enabling:** accounts ship disabled. Turn them on once the token is set:
  `uv run tradinglab-worker sources enable x` (or one, e.g. `x:deitaone`).
- **Offline development:** `TL_CONNECTOR_REPLAY=true` serves the synthetic timelines in
  `tests/fixtures/x/timelines.json`.
