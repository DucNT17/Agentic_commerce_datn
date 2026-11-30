"""Small in-process sliding-window rate limiter.

This is intentionally dependency-free and good enough for a single worker or
local deployment.  For multi-instance deployments back it with Redis.
"""

import threading
import time
from collections import deque

from fastapi import HTTPException, status

_WINDOW_STORE: dict[str, deque[float]] = {}
_STORE_LOCK = threading.Lock()
_MAX_KEYS = 10_000


def _prune_store(now: float, window: float) -> None:
    if len(_WINDOW_STORE) <= _MAX_KEYS:
        return
    stale = [key for key, hits in _WINDOW_STORE.items() if not hits or now - hits[-1] > window]
    for key in stale:
        _WINDOW_STORE.pop(key, None)


def check_rate_limit(key: str, limit: int, window_seconds: int = 60) -> None:
    """Raise HTTP 429 when ``key`` exceeds ``limit`` hits per window."""
    if limit <= 0:
        return

    now = time.monotonic()
    with _STORE_LOCK:
        hits = _WINDOW_STORE.setdefault(key, deque())
        while hits and now - hits[0] >= window_seconds:
            hits.popleft()

        if len(hits) >= limit:
            retry_after = max(1, int(window_seconds - (now - hits[0])) + 1)
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Quá nhiều yêu cầu. Vui lòng thử lại sau.",
                headers={"Retry-After": str(retry_after)},
            )

        hits.append(now)
        _prune_store(now, window_seconds)


def reset_rate_limits() -> None:
    """Clear all counters (used by tests)."""
    with _STORE_LOCK:
        _WINDOW_STORE.clear()
