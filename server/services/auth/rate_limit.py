"""
Fixed-window throttling.

We implement rate limiting as simple fixed window:
- The window starts at first recorded attempt, lazily expired once window_seconds elapsed.
- The window registry (`_buckets`) is keyed by (username, client IP address)
- The window registry is stored in memory and does NOT persist over restarts
- The window registry is made thread-safe with _lock
"""

from datetime import datetime, timezone
import threading

from config import cfg


class FixedWindowRateLimiter:
    def __init__(self, attempts: int, window_seconds: int):
        self.attempts = attempts
        self.window_seconds = window_seconds
        self._buckets: dict[tuple[str, str], tuple[float, int]] = {}
        self._lock = threading.Lock()

    def is_limited(self, key: tuple[str, str]) -> bool:
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                return False

            window_start, count = bucket
            now = self._now()
            if now - window_start >= self.window_seconds:
                self._buckets.pop(key, None)
                return False
            return count >= self.attempts

    def record_attempt(self, key: tuple[str, str]) -> None:
        with self._lock:
            now = self._now()
            window_start, count = self._buckets.get(key, (now, 0))
            if now - window_start >= self.window_seconds:
                window_start, count = now, 0
            self._buckets[key] = (window_start, count + 1)

    def clear(self, key: tuple[str, str]) -> None:
        with self._lock:
            self._buckets.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()

    @staticmethod
    def _now() -> float:
        return datetime.now(timezone.utc).timestamp()


register_rate_limiter = FixedWindowRateLimiter(
    attempts=cfg.auth.register_rate_limit_attempts,
    window_seconds=cfg.auth.register_rate_limit_window_seconds,
)


login_rate_limiter = FixedWindowRateLimiter(
    attempts=cfg.auth.login_rate_limit_attempts,
    window_seconds=cfg.auth.login_rate_limit_window_seconds,
)
