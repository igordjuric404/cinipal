"""Sliding-window per-token rate limiter (M04-04, REQ-API-033).

Defaults to 120 requests per 60-second sliding window per token id.
MemoryRateLimiter is the single-instance default; PostgresRateLimiter targets multi-instance deployments.
"""

import math
import threading
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol

DEFAULT_RATE_LIMIT = 120
DEFAULT_WINDOW_SECONDS = 60


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    limit: int
    remaining: int
    retry_after: int | None = None


class RateLimiter(Protocol):
    def check(self, org_id: str, token_id: str, now: datetime) -> RateLimitDecision: ...


def _retry_after_seconds(oldest: datetime, now: datetime, window_seconds: int) -> int:
    remaining_s = (oldest + timedelta(seconds=window_seconds) - now).total_seconds()
    return max(1, min(window_seconds, math.ceil(remaining_s)))


class MemoryRateLimiter:
    """Thread-safe in-process sliding-window rate limiter keyed by (org_id, token_id)."""

    def __init__(self, *, limit: int = DEFAULT_RATE_LIMIT, window_seconds: int = DEFAULT_WINDOW_SECONDS) -> None:
        if limit <= 0:
            raise ValueError("limit must be positive")
        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive")
        self.limit = limit
        self.window_seconds = window_seconds
        self._lock = threading.RLock()
        self._hits: dict[tuple[str, str], deque[datetime]] = {}

    def check(self, org_id: str, token_id: str, now: datetime) -> RateLimitDecision:
        cutoff = now - timedelta(seconds=self.window_seconds)
        key = (org_id, token_id)
        with self._lock:
            bucket = self._hits.get(key)
            if bucket is None:
                bucket = deque()
                self._hits[key] = bucket
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.limit:
                retry_after = _retry_after_seconds(bucket[0], now, self.window_seconds)
                return RateLimitDecision(allowed=False, limit=self.limit, remaining=0, retry_after=retry_after)
            bucket.append(now)
            return RateLimitDecision(allowed=True, limit=self.limit, remaining=self.limit - len(bucket))


class PostgresRateLimiter:
    """Multi-instance sliding-window rate limiter backed by the `rate_limit_hits` table."""

    def __init__(self, db, *, limit: int = DEFAULT_RATE_LIMIT, window_seconds: int = DEFAULT_WINDOW_SECONDS) -> None:
        if limit <= 0:
            raise ValueError("limit must be positive")
        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive")
        self.db = db
        self.limit = limit
        self.window_seconds = window_seconds

    def check(self, org_id: str, token_id: str, now: datetime) -> RateLimitDecision:
        cutoff = now - timedelta(seconds=self.window_seconds)
        with self.db.connection() as conn:
            conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"{org_id}:{token_id}",))
            conn.execute(
                "DELETE FROM rate_limit_hits WHERE org_id = %s AND token_id = %s AND hit_at <= %s",
                (org_id, token_id, cutoff),
            )
            stats = conn.execute(
                "SELECT count(*) AS cnt, min(hit_at) AS oldest"
                " FROM rate_limit_hits WHERE org_id = %s AND token_id = %s AND hit_at > %s",
                (org_id, token_id, cutoff),
            ).fetchone()
            count = int(stats["cnt"])
            if count >= self.limit:
                retry_after = _retry_after_seconds(stats["oldest"], now, self.window_seconds)
                return RateLimitDecision(allowed=False, limit=self.limit, remaining=0, retry_after=retry_after)
            conn.execute(
                "INSERT INTO rate_limit_hits (org_id, token_id, hit_at) VALUES (%s, %s, %s)",
                (org_id, token_id, now),
            )
            return RateLimitDecision(allowed=True, limit=self.limit, remaining=self.limit - (count + 1))
