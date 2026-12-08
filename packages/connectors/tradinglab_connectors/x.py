"""X adapter: one account's posts through the official API v2 user timeline.

Each account is its own source (``x:<handle>``). The account id is looked up once and
kept in the cursor. A sweep pages from the newest post back to the previous sweep's
newest id (``since_id``), so nothing is fetched twice. Reposts are excluded: they are
someone else's words.

Edits: X gives an edited post a new id and lists every version in
``edit_history_tweet_ids``. The first id is used as the external id, so an edit
updates the stored post in place instead of adding a second one.
"""

import json
from datetime import UTC, datetime, timedelta

import httpx

from tradinglab_connectors.base import PermanentError, rate_limit_remaining, request_json
from tradinglab_core.schemas import ContentItemIn, FetchPage

API_URL = "https://api.x.com/2"
PAGE_SIZE = 100
INITIAL_LOOKBACK = timedelta(days=7)
FIELDS = "created_at,lang,public_metrics,edit_history_tweet_ids"


def parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class XAdapter:
    def __init__(
        self, client: httpx.Client, handle: str, bearer_token: str | None, now: datetime | None = None
    ):
        self.client = client
        self.handle = handle
        self.source_key = f"x:{handle.lower()}"
        self.bearer_token = bearer_token
        self.now = now

    def _get(self, path: str, params: dict) -> tuple[dict, int | None]:
        body, headers = request_json(
            self.client,
            "GET",
            f"{API_URL}{path}",
            params=params,
            headers={"Authorization": f"Bearer {self.bearer_token}"},
        )
        # X reports a missing or suspended account as a 200 with only an "errors" list.
        if "data" not in body and body.get("errors") and "meta" not in body:
            raise PermanentError(f"X: {body['errors'][0].get('detail', body['errors'][0])}"[:200])
        return body, rate_limit_remaining(headers)

    def fetch(self, cursor: str | None) -> FetchPage:
        """Cursor: ``{"uid", "since_id", "token", "newest_id"}``.

        ``token`` is X's pagination token for the sweep in progress and ``newest_id`` the
        newest post seen in it; it becomes ``since_id`` once the sweep completes.
        """
        if not self.bearer_token:
            raise PermanentError("TL_X_BEARER_TOKEN is not set")
        now = self.now or datetime.now(UTC)
        state = json.loads(cursor) if cursor else {}
        if "uid" not in state:
            user, _ = self._get(f"/users/by/username/{self.handle}", {})
            state = {"uid": user["data"]["id"]}
        params = {"max_results": PAGE_SIZE, "tweet.fields": FIELDS, "exclude": "retweets"}
        if state.get("since_id"):
            params["since_id"] = state["since_id"]
        else:
            params["start_time"] = (now - INITIAL_LOOKBACK).strftime("%Y-%m-%dT%H:%M:%SZ")
        if state.get("token"):
            params["pagination_token"] = state["token"]
        body, remaining = self._get(f"/users/{state['uid']}/tweets", params)
        meta = body.get("meta", {})
        items = [self._to_item(post) for post in body.get("data", []) if post.get("created_at")]
        items = [i for i in items if i.published_at <= now]
        # The first page of a sweep carries the newest id; keep it until the sweep completes.
        newest_id = state.get("newest_id") or meta.get("newest_id") or state.get("since_id")
        base = {"uid": state["uid"], "since_id": state.get("since_id")}

        if meta.get("next_token"):
            following = json.dumps({**base, "token": meta["next_token"], "newest_id": newest_id})
            return FetchPage(
                items=items, next_cursor=following, resume_cursor=following, rate_limit_remaining=remaining
            )
        done = json.dumps({**base, "since_id": newest_id})
        return FetchPage(items=items, resume_cursor=done, rate_limit_remaining=remaining)

    def _to_item(self, post: dict) -> ContentItemIn:
        versions = post.get("edit_history_tweet_ids") or [post["id"]]
        original = versions[0]
        metrics = post.get("public_metrics") or {}
        created = parse_time(post["created_at"])
        return ContentItemIn(
            source_key=self.source_key,
            external_id=original,
            url=f"https://x.com/{self.handle}/status/{original}",
            author=f"@{self.handle}",
            text=post.get("text", "").strip(),
            language=post.get("lang"),
            # An edited version's created_at is when the edit was made.
            published_at=created if len(versions) == 1 else self._first_seen(original, created),
            edited_at=created if len(versions) > 1 else None,
            engagement={
                "likes": int(metrics.get("like_count") or 0),
                "reposts": int(metrics.get("retweet_count") or 0),
                "replies": int(metrics.get("reply_count") or 0),
            },
            raw={"id": post["id"], "versions": versions, "lang": post.get("lang")},
        )

    @staticmethod
    def _first_seen(original_id: str, fallback: datetime) -> datetime:
        """Recover the original post time from its snowflake id (milliseconds since the X epoch)."""
        try:
            return datetime.fromtimestamp(((int(original_id) >> 22) + 1288834974657) / 1000, UTC)
        except ValueError:
            return fallback
