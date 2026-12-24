"""Rate limits that let requests through, unlimited, when the cache is down."""

import logging

from django.conf import settings
from rest_framework.throttling import AnonRateThrottle, SimpleRateThrottle, UserRateThrottle

logger = logging.getLogger("seatlock.throttle")


class FailOpen:
    def allow_request(self, request, view):
        if not settings.RATE_LIMITS_ENABLED:
            return True
        try:
            return super().allow_request(request, view)
        except Exception as error:  # Availability matters more than the limit.
            logger.warning("rate limit skipped, cache unavailable: %s", type(error).__name__)
            return True


class AnonThrottle(FailOpen, AnonRateThrottle):
    pass


class UserThrottle(FailOpen, UserRateThrottle):
    def get_cache_key(self, request, view):
        # Anonymous callers are limited by AnonThrottle only.
        if not (request.user and request.user.is_authenticated):
            return None
        return super().get_cache_key(request, view)


class PerAddress(FailOpen, SimpleRateThrottle):
    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class LoginThrottle(PerAddress):
    scope = "login"


class SignUpThrottle(PerAddress):
    scope = "signup"


class RefreshThrottle(PerAddress):
    scope = "refresh"


class SearchThrottle(PerAddress):
    scope = "search"
