"""
Tests for the Token Bucket rate limiter (app/rate_limiter.py).

These test the pure algorithm directly, with a controlled fake clock,
so they're deterministic and don't depend on real wall-clock timing.
"""
from app.rate_limiter import TokenBucket, RateLimiter


def test_bucket_starts_full_and_allows_burst_up_to_capacity():
    bucket = TokenBucket(capacity=5, refill_rate=1)
    now = 1000.0
    # Should allow exactly `capacity` requests back-to-back with no time passing.
    for _ in range(5):
        assert bucket.allow(now=now) is True
    # The 6th request, still at the same instant, should be rejected.
    assert bucket.allow(now=now) is False


def test_bucket_refills_over_time():
    bucket = TokenBucket(capacity=5, refill_rate=1)  # 1 token/sec
    now = 1000.0
    # Drain it completely.
    for _ in range(5):
        assert bucket.allow(now=now) is True
    assert bucket.allow(now=now) is False

    # 2 seconds later, 2 tokens should have refilled.
    now += 2.0
    assert bucket.allow(now=now) is True
    assert bucket.allow(now=now) is True
    assert bucket.allow(now=now) is False  # only 2 were available


def test_bucket_never_exceeds_capacity():
    bucket = TokenBucket(capacity=5, refill_rate=10)  # fast refill
    now = 1000.0
    # Let a huge amount of time pass with no requests.
    now += 1000.0
    remaining = bucket.tokens_remaining(now=now)
    assert remaining == 5  # capped at capacity, not 10000+


def test_bucket_allows_steady_sustained_rate():
    # At exactly the refill rate, requests spaced 1 second apart should
    # always succeed indefinitely (this is the "sustained rate" guarantee).
    bucket = TokenBucket(capacity=3, refill_rate=1)
    now = 1000.0
    for _ in range(3):
        assert bucket.allow(now=now) is True
    assert bucket.allow(now=now) is False

    for _ in range(20):
        now += 1.0
        assert bucket.allow(now=now) is True
        # immediately trying again at the same instant should fail
        assert bucket.allow(now=now) is False


def test_ratelimiter_tracks_separate_clients_independently():
    limiter = RateLimiter(capacity=2, refill_rate=1)
    # Client A uses up its allowance.
    assert limiter.allow("client-a") is True
    assert limiter.allow("client-a") is True
    assert limiter.allow("client-a") is False

    # Client B should be completely unaffected — separate bucket.
    assert limiter.allow("client-b") is True
    assert limiter.allow("client-b") is True
    assert limiter.allow("client-b") is False


def test_ratelimiter_same_client_key_reuses_same_bucket():
    limiter = RateLimiter(capacity=3, refill_rate=1)
    assert limiter.allow("same-key") is True
    assert limiter.allow("same-key") is True
    remaining = limiter.tokens_remaining("same-key")
    assert 0.9 <= remaining <= 1.1  # one token left, roughly (allowing float/clock drift)
