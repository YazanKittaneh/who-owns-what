import logging

from django.core.cache.backends.locmem import LocMemCache
from django.core.cache.backends.redis import RedisCache
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)


class RateLimitCache(RedisCache):
    """Redis for the rate limiter's counters, without making the site depend on it.

    django-ratelimit calls `add` and `incr` on every request and lets their errors
    through, so losing Redis would turn every page into a 500. Until Redis is back,
    each worker counts for itself: limits are looser, but still there.
    """

    def __init__(self, server, params):
        super().__init__(server, params)
        self.local = LocMemCache("rate-limit-fallback", {})

    def add(self, key, value, *args, **kwargs):
        try:
            return super().add(key, value, *args, **kwargs)
        except RedisError as error:
            logger.warning("Counting requests locally, Redis failed: %s", error)
            return self.local.add(key, value, *args, **kwargs)

    def incr(self, key, delta=1, version=None):
        try:
            return super().incr(key, delta, version)
        except RedisError:
            # Redis may have failed between `add` and now, so the key can be new.
            self.local.add(key, 0, version=version)
            return self.local.incr(key, delta, version)
