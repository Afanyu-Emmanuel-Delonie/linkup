from app.extensions import redis_client

RATE_LIMIT_PREFIX = "ratelimit:"


def is_rate_limited(bucket: str, key: str, max_events: int, window_seconds: int) -> bool:
    """Fixed-window rate limiter backed by Redis. Returns True once the caller
    has exceeded `max_events` within the current `window_seconds` window."""
    redis_key = f"{RATE_LIMIT_PREFIX}{bucket}:{key}"
    count = redis_client.incr(redis_key)
    if count == 1:
        redis_client.expire(redis_key, window_seconds)
    return count > max_events
