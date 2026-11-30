"""Unit tests for the in-process rate limiter."""

import pytest
from fastapi import HTTPException

from app.services.rate_limit import check_rate_limit, reset_rate_limits


@pytest.fixture(autouse=True)
def _clean_store():
    reset_rate_limits()
    yield
    reset_rate_limits()


def test_allows_requests_up_to_limit():
    for _ in range(3):
        check_rate_limit("user:1", limit=3, window_seconds=60)


def test_rejects_request_over_limit_with_retry_after():
    for _ in range(2):
        check_rate_limit("user:1", limit=2, window_seconds=60)

    with pytest.raises(HTTPException) as exc_info:
        check_rate_limit("user:1", limit=2, window_seconds=60)

    assert exc_info.value.status_code == 429
    assert "Retry-After" in (exc_info.value.headers or {})


def test_keys_are_isolated():
    for _ in range(2):
        check_rate_limit("user:1", limit=2, window_seconds=60)

    # A different principal still has its own budget.
    check_rate_limit("user:2", limit=2, window_seconds=60)
