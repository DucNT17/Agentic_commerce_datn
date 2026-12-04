"""Sliding-window rate limiter with optional Redis backend and in-process fallback.

When ``settings.redis_url`` is configured and the ``redis`` client is available,
uses an atomic Redis sorted-set sliding window so limits work across multiple
Uvicorn workers. Otherwise falls back cleanly to an in-process deque store.
"""

import threading
import time
import uuid
from collections import deque
from typing import Any, Optional

from fastapi import HTTPException, status
from loguru import logger

from app.config import settings

_WINDOW_STORE: dict[str, deque[float]] = {}
_STORE_LOCK = threading.Lock()
_MAX_KEYS = 10_000

_REDIS_CLIENT: Optional[Any] = None
_REDIS_INIT_FAILED = False


def _get_redis_client() -> Optional[Any]:
    global _REDIS_CLIENT, _REDIS_INIT_FAILED
    if not settings.redis_url or _REDIS_INIT_FAILED:
        return None
    if _REDIS_CLIENT is not None:
        return _REDIS_CLIENT
    try:
        import redis  # type: ignore[import-not-found]

        client = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=1.5, socket_timeout=1.5)
        client.ping()
        _REDIS_CLIENT = client
        logger.info("Rate limiter connected to Redis")
        return _REDIS_CLIENT
    except Exception as exc:  # noqa: BLE001
        logger.warning("Redis unavailable for rate limiter, falling back to in-memory: {}", exc)
        _REDIS_INIT_FAILED = True
        return None


def _check_rate_limit_redis(client: Any, key: str, limit: int, window_seconds: int) -> None:
    now = time.time()
    window_start = now - window_seconds
    redis_key = f"rl:{key}"
    member = f"{now}:{uuid.uuid4().hex[:8]}"

    pipe = client.pipeline()
    pipe.zremrangebyscore(redis_key, 0, window_start)
    pipe.zcard(redis_key)
    pipe.zrange(redis_key, 0, 0, withscores=True)
    _, current_count, oldest = pipe.execute()

    if int(current_count) >= limit:
        oldest_ts = float(oldest[0][1]) if oldest else now
        retry_after = max(1, int(window_seconds - (now - oldest_ts)) + 1)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Quá nhiều yêu cầu. Vui lòng thử lại sau.",
            headers={"Retry-After": str(retry_after)},
        )

    pipe = client.pipeline()
    pipe.zadd(redis_key, {member: now})
    pipe.expire(redis_key, window_seconds + 5)
    pipe.execute()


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

    client = _get_redis_client()
    if client is not None:
        try:
            _check_rate_limit_redis(client, key, limit, window_seconds)
            return
        except HTTPException:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.warning("Redis rate limit failed, falling back to in-memory: {}", exc)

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
    """Clear all in-memory counters (used by tests)."""
    global _REDIS_CLIENT, _REDIS_INIT_FAILED
    with _STORE_LOCK:
        _WINDOW_STORE.clear()
    _REDIS_CLIENT = None
    _REDIS_INIT_FAILED = False
