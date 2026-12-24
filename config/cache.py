from redis.backoff import NoBackoff
from redis.retry import Retry


def caches_for(url: str | None) -> dict:
    """Redis when a URL is given, so limits are shared; otherwise in memory."""
    if not url:
        return {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
    return {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": url,
            # A request must not wait for a broken cache.
            "OPTIONS": {
                "socket_connect_timeout": 0.5,
                "socket_timeout": 0.5,
                "retry": Retry(NoBackoff(), 0),
            },
        }
    }
