"""Simple in-memory sliding-window rate limiter.

Provides app-side rate limiting so the API returns a proper JSON 429
(instead of relying on platform-level throttling that returns raw-text
429s the UI can't parse — see audit C5 / H4-2). Suitable for a single-worker
demo backend; multi-worker deployments would need a shared store.
"""
from __future__ import annotations

import threading
import time
from collections import deque


class SlidingWindowRateLimiter:
    def __init__(self, max_requests: int, window_seconds: float) -> None:
        self._max = max_requests
        self._window = window_seconds
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        """Return True if the request is allowed, False if it should be 429'd."""
        now = time.monotonic()
        with self._lock:
            bucket = self._hits.setdefault(key, deque())
            # Drop hits that have fallen outside the window.
            while bucket and now - bucket[0] > self._window:
                bucket.popleft()
            if len(bucket) >= self._max:
                return False
            bucket.append(now)
            return True

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._hits.clear()
            else:
                self._hits.pop(key, None)


# Auth endpoints: 10 attempts per 5 minutes per (IP, email) pair, plus a
# generous per-IP ceiling. Keying only by IP locked out every user behind a
# shared proxy (Vercel -> Render, corporate NAT) after 10 total attempts.
_login_limiter = SlidingWindowRateLimiter(max_requests=10, window_seconds=300)
_register_limiter = SlidingWindowRateLimiter(max_requests=10, window_seconds=300)
_ip_limiter = SlidingWindowRateLimiter(max_requests=60, window_seconds=300)
RATE_LIMIT_WINDOW_SECONDS = 300


def check_login_rate(key: str) -> bool:
    return _login_limiter.allow(key)


def check_register_rate(key: str) -> bool:
    return _register_limiter.allow(key)


def check_ip_rate(ip: str) -> bool:
    return _ip_limiter.allow(ip)


def rate_limit_headers() -> dict[str, str]:
    return {"Retry-After": str(RATE_LIMIT_WINDOW_SECONDS)}


def reset_rate_limits() -> None:
    """Clear all buckets (useful for isolated tests)."""
    _login_limiter.reset()
    _register_limiter.reset()
    _ip_limiter.reset()
