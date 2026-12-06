"""
Token Bucket rate limiting.

Why Token Bucket (not just "count requests per minute"): a plain fixed-window
counter resets sharply at each window boundary, which lets a client burst
2x their limit right at the edge of two windows. The token bucket algorithm
(Tanenbaum/networking literature; the same idea underlies rate limiting in
AWS API Gateway, Stripe's API, and most production systems) instead models
a bucket that:

  - holds up to `capacity` tokens
  - refills continuously at `refill_rate` tokens per second
  - costs 1 token per request; a request is allowed only if a token is
    available, otherwise it's rejected

This smooths bursts fairly: a client can spend a short burst of saved-up
tokens, but can never sustain more than `refill_rate` requests/sec on average,
and there's no "reset edge" to exploit.

This module is pure logic (no FastAPI/network dependency) so it's trivial
to unit test on its own, independent of the HTTP layer.
"""
import threading
import time
from dataclasses import dataclass, field
from typing import Dict


@dataclass
class TokenBucket:
    """A single client's bucket."""
    capacity: float
    refill_rate: float  # tokens added per second
    tokens: float = field(default=None)  # type: ignore[assignment]
    # None means "not yet initialized". We deliberately do NOT default this to
    # time.monotonic() here: a bucket may be driven by a fake clock (as the
    # tests do, starting at e.g. now=1000.0) rather than the real one. If we
    # stamped last_refill with the real clock at construction time, the first
    # fake "now" passed in later could be far *smaller* than that real
    # timestamp, making elapsed time negative and permanently preventing any
    # refill. Instead, the first call to _refill() establishes the baseline
    # using whatever clock is actually in use, real or fake.
    last_refill: float = field(default=None)  # type: ignore[assignment]

    def __post_init__(self):
        if self.tokens is None:
            self.tokens = self.capacity

    def _refill(self, now: float) -> None:
        if self.last_refill is None:
            # First time we've seen any clock value for this bucket — just
            # record it as the baseline. The bucket already starts full
            # (tokens == capacity), so there's nothing to refill yet.
            self.last_refill = now
            return
        elapsed = now - self.last_refill
        if elapsed <= 0:
            return
        self.tokens = min(self.capacity, self.tokens + elapsed * self.refill_rate)
        self.last_refill = now

    def allow(self, now: float = None, cost: float = 1.0) -> bool:
        """Try to spend `cost` tokens. Returns True if allowed, False if the
        bucket doesn't have enough tokens right now."""
        if now is None:
            now = time.monotonic()
        self._refill(now)
        if self.tokens >= cost:
            self.tokens -= cost
            return True
        return False

    def tokens_remaining(self, now: float = None) -> float:
        if now is None:
            now = time.monotonic()
        self._refill(now)
        return self.tokens


class RateLimiter:
    """Keeps one TokenBucket per client key (e.g. API key or IP address),
    thread-safe so it's correct under FastAPI's threaded request handling."""

    def __init__(self, capacity: float = 20, refill_rate: float = 5):
        self.capacity = capacity
        self.refill_rate = refill_rate
        self._buckets: Dict[str, TokenBucket] = {}
        self._lock = threading.Lock()

    def _get_bucket(self, key: str) -> TokenBucket:
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                bucket = TokenBucket(capacity=self.capacity, refill_rate=self.refill_rate)
                self._buckets[key] = bucket
            return bucket

    def allow(self, key: str) -> bool:
        return self._get_bucket(key).allow()

    def tokens_remaining(self, key: str) -> float:
        return self._get_bucket(key).tokens_remaining()
