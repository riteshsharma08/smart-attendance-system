from django.conf import settings
from django.core.cache import cache


def is_rate_limited(scope: str, identifier: str, max_attempts: int | None = None, window_seconds: int | None = None) -> tuple[bool, int]:
    """
    Fixed-window rate limiter backed by Django's cache.
    Returns (limited: bool, remaining_attempts: int).
    """
    limit = max_attempts if max_attempts is not None else getattr(settings, "ATTENDANCE_RATE_LIMIT_MAX_ATTEMPTS", 10)
    window = window_seconds if window_seconds is not None else getattr(settings, "ATTENDANCE_RATE_LIMIT_WINDOW_SECONDS", 60)
    if limit <= 0 or window <= 0:
        return False, 999

    cache_key = f"rl:{scope}:{identifier}"
    added = cache.add(cache_key, 1, timeout=window)
    if added:
        return False, max(limit - 1, 0)

    try:
        current = cache.incr(cache_key)
    except ValueError:
        cache.set(cache_key, 1, timeout=window)
        return False, max(limit - 1, 0)

    if current > limit:
        return True, 0
    return False, max(limit - current, 0)
