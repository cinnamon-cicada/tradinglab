"""Source-adapter protocol, error taxonomy, and retry policy shared by every connector."""

import hashlib
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Protocol
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx

from tradinglab_core.schemas import FetchPage

TRACKING_PREFIXES = ("utm_", "fbclid", "gclid", "mc_", "cmpid", "ocid")


def canonical_url(url: str) -> str:
    """Lower-case scheme/host, drop fragments, trailing slashes, and tracking parameters."""
    parts = urlsplit(url.strip())
    query = [(k, v) for k, v in parse_qsl(parts.query) if not k.lower().startswith(TRACKING_PREFIXES)]
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower() or "https", parts.netloc.lower(), path, urlencode(query), ""))


def url_id(url: str) -> str:
    """Stable external id for providers whose ids are not shared across endpoints."""
    return hashlib.sha1(url.encode()).hexdigest()


class SourceError(Exception):
    """Base class for connector failures that are recorded in source health."""


class TransientError(SourceError):
    """Retryable: timeouts, 5xx, malformed throttling responses."""


class RateLimitedError(TransientError):
    def __init__(self, message: str, retry_after: timedelta | None = None):
        super().__init__(message)
        self.retry_after = retry_after


class PermanentError(SourceError):
    """Not retryable without operator action: bad credentials, 4xx, schema drift."""


class SourceAdapter(Protocol):
    """Fetches one page of items after ``cursor`` and returns the cursor to resume from."""

    source_key: str

    def fetch(self, cursor: str | None) -> FetchPage: ...


@dataclass(frozen=True)
class RetryPolicy:
    attempts: int = 3
    base_delay: float = 2.0
    max_delay: float = 30.0


def with_retries[T](call: Callable[[], T], policy: RetryPolicy) -> T:
    """Retry transient failures with exponential backoff; honour Retry-After when given."""
    for attempt in range(1, policy.attempts + 1):
        try:
            return call()
        except TransientError as exc:
            if attempt == policy.attempts:
                raise
            delay = min(policy.max_delay, policy.base_delay * 2 ** (attempt - 1))
            if isinstance(exc, RateLimitedError) and exc.retry_after:
                delay = max(delay, exc.retry_after.total_seconds())
                if delay > policy.max_delay:
                    raise
            time.sleep(delay)
    raise AssertionError("unreachable")


def get_json(client: httpx.Client, url: str, params: dict) -> dict:
    """GET a JSON document, translating transport and status failures into the error taxonomy."""
    try:
        response = client.get(url, params=params)
    except httpx.TimeoutException as exc:
        raise TransientError(f"timeout: {exc}") from exc
    except httpx.TransportError as exc:
        raise TransientError(f"transport: {exc}") from exc
    if response.status_code == 429:
        retry_after = response.headers.get("retry-after")
        wait = timedelta(seconds=int(retry_after)) if retry_after and retry_after.isdigit() else None
        raise RateLimitedError("HTTP 429 rate limited", wait)
    if response.status_code >= 500:
        raise TransientError(f"HTTP {response.status_code}")
    if response.status_code >= 400:
        raise PermanentError(f"HTTP {response.status_code}: {response.text[:200]}")
    try:
        return response.json()
    except ValueError as exc:
        raise TransientError(f"non-JSON response: {response.text[:120]!r}") from exc
