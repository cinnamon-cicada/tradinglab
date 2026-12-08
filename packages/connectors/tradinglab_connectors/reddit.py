"""Reddit adapter: new posts in one community through the official OAuth API.

Each community is its own source (``reddit:<community>``) with its own cursor, backoff,
and health row. All communities share one app-only OAuth token and one rate-limit
window, so the token is cached per client id and the ingest job stops the remaining
communities once Reddit throttles one of them.

Only submissions are read; comments are out of scope for the first release.
"""

import json
from datetime import UTC, datetime, timedelta

import httpx

from tradinglab_connectors.base import (
    PermanentError,
    rate_limit_remaining,
    request_json,
)
from tradinglab_core.schemas import ContentItemIn, FetchPage

TOKEN_URL = "https://www.reddit.com/api/v1/access_token"
API_URL = "https://oauth.reddit.com"
PAGE_SIZE = 100
# Re-read recent posts so edits and deletions shortly after posting are picked up.
OVERLAP = timedelta(hours=6)
INITIAL_LOOKBACK = timedelta(days=2)
# Self-text beyond this is not stored (see docs/source-policies/reddit.md).
MAX_TEXT = 4000
REMOVED = {"[deleted]", "[removed]"}

# client id -> (access token, expiry); shared by every community adapter in the process.
_TOKENS: dict[str, tuple[str, datetime]] = {}


class RedditAdapter:
    def __init__(
        self,
        client: httpx.Client,
        community: str,
        client_id: str | None,
        client_secret: str | None,
        now: datetime | None = None,
    ):
        self.client = client
        self.community = community
        self.source_key = f"reddit:{community.lower()}"
        self.client_id = client_id
        self.client_secret = client_secret
        self.now = now

    def _token(self, now: datetime) -> str:
        if not (self.client_id and self.client_secret):
            raise PermanentError("TL_REDDIT_CLIENT_ID and TL_REDDIT_CLIENT_SECRET are not set")
        cached = _TOKENS.get(self.client_id)
        if cached and cached[1] > now:
            return cached[0]
        body, _ = request_json(
            self.client,
            "POST",
            TOKEN_URL,
            data={"grant_type": "client_credentials"},
            auth=(self.client_id, self.client_secret),
        )
        if "access_token" not in body:
            raise PermanentError(f"Reddit token request refused: {str(body)[:120]}")
        # Renew a minute early so a page never starts with a token about to expire.
        expiry = now + timedelta(seconds=int(body.get("expires_in", 3600)) - 60)
        _TOKENS[self.client_id] = (body["access_token"], expiry)
        return body["access_token"]

    def fetch(self, cursor: str | None) -> FetchPage:
        """Walk /new from the newest post back to the previous sweep's newest post (minus overlap).

        Cursor: ``{"since", "after", "newest"}``. ``after`` is Reddit's listing token for
        the next page of the sweep in progress; it is absent between sweeps.
        """
        now = self.now or datetime.now(UTC)
        token = self._token(now)
        state = json.loads(cursor) if cursor else {}
        since = datetime.fromisoformat(state["since"]) if "since" in state else now - INITIAL_LOOKBACK
        newest = datetime.fromisoformat(state["newest"]) if state.get("newest") else since
        params = {"limit": PAGE_SIZE, "raw_json": 1}
        if state.get("after"):
            params["after"] = state["after"]
        body, headers = request_json(
            self.client,
            "GET",
            f"{API_URL}/r/{self.community}/new",
            params=params,
            headers={"Authorization": f"bearer {token}"},
        )
        if not isinstance(body, dict) or body.get("kind") != "Listing":
            raise PermanentError(f"unexpected Reddit payload: {str(body)[:120]}")
        posts = [c["data"] for c in body["data"].get("children", []) if c.get("kind") == "t3"]
        floor = since - OVERLAP
        items = [self._to_item(p) for p in posts if p.get("created_utc")]
        items = [i for i in items if i.published_at <= now]
        newest = max([newest, *(i.published_at for i in items)])
        reached_floor = any(i.published_at < floor for i in items)
        items = [i for i in items if i.published_at >= floor]
        after = body["data"].get("after")
        remaining = rate_limit_remaining(headers)

        if after and not reached_floor:
            following = json.dumps({"since": since.isoformat(), "after": after, "newest": newest.isoformat()})
            return FetchPage(
                items=items,
                next_cursor=following,
                resume_cursor=following,
                rate_limit_remaining=remaining,
            )
        return FetchPage(
            items=items,
            resume_cursor=json.dumps({"since": newest.isoformat()}),
            rate_limit_remaining=remaining,
        )

    def _to_item(self, post: dict) -> ContentItemIn:
        title = (post.get("title") or "").strip()
        body = (post.get("selftext") or "").strip()
        deleted = body in REMOVED or post.get("author") in REMOVED or bool(post.get("removed_by_category"))
        edited = post.get("edited")
        return ContentItemIn(
            source_key=self.source_key,
            external_id=post["name"],
            url=f"https://www.reddit.com{post['permalink']}",
            # Removed posts keep only their identity, so nothing the author withdrew is retained.
            author=None if deleted else post.get("author"),
            title=None if deleted else title,
            text="[removed]" if deleted else (body[:MAX_TEXT] or title),
            language="en",
            published_at=datetime.fromtimestamp(float(post["created_utc"]), UTC),
            edited_at=datetime.fromtimestamp(float(edited), UTC)
            if isinstance(edited, int | float) and not isinstance(edited, bool) and edited
            else None,
            deleted=deleted,
            engagement={
                "score": int(post.get("score") or 0),
                "comments": int(post.get("num_comments") or 0),
            },
            raw={
                k: post.get(k)
                for k in ("id", "subreddit", "link_flair_text", "url", "is_self", "upvote_ratio")
            },
        )
