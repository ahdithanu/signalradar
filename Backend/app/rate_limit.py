"""Per-key request budgets (token bucket), kept in process memory.

Each key (a user id) may make `per_minute` requests in a burst and then one
more every 60/per_minute seconds. Buckets live in this process only, which is
right for the current single API instance; running several instances needs a
shared store (see docs/adr/0004-request-limits.md).
"""

from __future__ import annotations

import threading
import time
from typing import Callable

# Tolerance for float rounding when a bucket has refilled to exactly 1 token.
_EPSILON = 1e-9


class RateLimiter:
    def __init__(self, per_minute: int, clock: Callable[[], float] = time.monotonic):
        self.per_minute = per_minute
        self._clock = clock
        self._buckets: dict[str, tuple[float, float]] = {}  # key -> (tokens, updated_at)
        self._lock = threading.Lock()
        self._last_prune = clock()

    def hit(self, key: str) -> float | None:
        """Spend one request for `key`.

        Returns None when the request is allowed, otherwise the number of
        seconds until the next request would be allowed. A budget of 0 or
        less disables limiting.
        """
        if self.per_minute <= 0:
            return None
        capacity = float(self.per_minute)
        now = self._clock()
        with self._lock:
            tokens, updated_at = self._buckets.get(key, (capacity, now))
            # Multiply before dividing so whole-second refills are exact.
            tokens = min(capacity, tokens + (now - updated_at) * self.per_minute / 60.0)
            if tokens >= 1.0 - _EPSILON:
                self._buckets[key] = (tokens - 1.0, now)
                self._prune(now)
                return None
            self._buckets[key] = (tokens, now)
            return (1.0 - tokens) * 60.0 / self.per_minute

    def _prune(self, now: float) -> None:
        """Forget buckets idle for a minute (they would be full again anyway)."""
        if now - self._last_prune < 60.0:
            return
        self._last_prune = now
        idle = [k for k, (_, updated_at) in self._buckets.items() if now - updated_at >= 60.0]
        for k in idle:
            del self._buckets[k]
