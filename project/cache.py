import logging
import time

from django.core.cache.backends.locmem import LocMemCache
from django.core.cache.backends.redis import RedisCache
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)
RETRY_REDIS_AFTER_SECONDS = 5


class RateLimitCache(RedisCache):
    """Redis for the rate limiter's counters, without making the site depend on it.

    django-ratelimit calls `add` and `incr` on every request and lets their errors
    through, so losing Redis would turn every page into a 500. Until Redis is back,
    each worker counts for itself: limits are looser, but still there.
    """

    def __init__(self, server, params):
        super().__init__(server, params)
        self.local = LocMemCache("rate-limit-fallback", {})
        self.redis_down_until = 0.0

    def try_redis(self, operation, *args, **kwargs):
        """Return (True, result), or (False, None) while Redis is unreachable."""
        if time.monotonic() < self.redis_down_until:
            return False, None
        try:
            return True, operation(*args, **kwargs)
        except RedisError as error:
            self.redis_down_until = time.monotonic() + RETRY_REDIS_AFTER_SECONDS
            logger.warning("Counting requests locally, Redis failed: %s", error)
            return False, None

    def add(self, key, value, *args, **kwargs):
        reached, added = self.try_redis(super().add, key, value, *args, **kwargs)
        return added if reached else self.local.add(key, value, *args, **kwargs)

    def incr(self, key, delta=1, version=None):
        reached, count = self.try_redis(super().incr, key, delta, version)
        if reached:
            return count
        # Redis may have failed between `add` and now, so the key can be new.
        self.local.add(key, 0, version=version)
        return self.local.incr(key, delta, version)
