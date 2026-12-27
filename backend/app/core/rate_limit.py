"""Lightweight single-process in-memory sliding-window rate limiter.

IMPORTANT ARCHITECTURE CONSTRAINT:
This limiter holds counters strictly inside the running Python process memory.
It is suitable for the initial single-worker deployment (`--workers 1`) and is
NOT a distributed rate limiter across multiple workers or Render instances.
"""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from collections.abc import Callable

from fastapi import HTTPException, Request, status

from app.core.config import settings

_MAX_TRACKED_KEYS = 10_000
_WINDOW_SECONDS = 60.0


class InMemoryRateLimiter:
    """Thread-safe sliding-window rate limiter keyed by `(bucket, client_ip)`."""

    def __init__(self, *, window_seconds: float = _WINDOW_SECONDS):
        self._window = window_seconds
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = {}

    def _prune_locked(self, now: float) -> None:
        cutoff = now - self._window
        stale_keys: list[str] = []
        for key, timestamps in self._hits.items():
            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()
            if not timestamps:
                stale_keys.append(key)
        for key in stale_keys:
            del self._hits[key]

    def check(self, key: str, max_requests: int) -> tuple[bool, int]:
        """Record one request for `key`; return `(allowed, retry_after_seconds)`."""
        now = time.monotonic()
        cutoff = now - self._window

        with self._lock:
            if len(self._hits) >= _MAX_TRACKED_KEYS:
                self._prune_locked(now)
                if len(self._hits) >= _MAX_TRACKED_KEYS and key not in self._hits:
                    # Reject new keys conservatively under memory pressure.
                    return False, max(1, int(math.ceil(self._window)))

            timestamps = self._hits.get(key)
            if timestamps is None:
                timestamps = deque()
                self._hits[key] = timestamps

            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()

            if len(timestamps) >= max_requests:
                oldest = timestamps[0]
                retry_after = max(1, int(math.ceil((oldest + self._window) - now)))
                return False, retry_after

            timestamps.append(now)
            return True, 0

    def reset(self) -> None:
        """Clear all recorded rate-limit counters (intended for isolated tests)."""
        with self._lock:
            self._hits.clear()


rate_limiter = InMemoryRateLimiter()


def get_client_ip(request: Request) -> str:
    """Resolve client IP without blindly trusting spoofable proxy headers."""
    if settings.RATE_LIMIT_TRUST_PROXY_HEADERS:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            first = forwarded.split(",", 1)[0].strip()
            if first:
                return first
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def rate_limit(
    bucket: str,
    limit_getter: Callable[[], int],
) -> Callable[[Request], None]:
    """Create a FastAPI dependency enforcing a configurable per-minute limit."""

    def dependency(request: Request) -> None:
        if not settings.RATE_LIMIT_ENABLED:
            return
        max_requests = limit_getter()
        client_key = f"{bucket}:{get_client_ip(request)}"
        allowed, retry_after = rate_limiter.check(client_key, max_requests)
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests. Please wait before trying again.",
                headers={"Retry-After": str(retry_after)},
            )

    return dependency
