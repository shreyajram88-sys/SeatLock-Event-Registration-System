"""Django's admin login isn't a DRF view, so it needs the login limit added."""

from math import ceil

from django.contrib import admin
from django.http import JsonResponse

from config.throttles import LoginThrottle


def limited_admin_login(request):
    if request.method == "POST":
        throttle = LoginThrottle()
        # Shares the API login limit, so switching doors doesn't buy more tries.
        if not throttle.allow_request(request, None):
            response = JsonResponse(
                {"detail": "Too many login attempts.", "code": "throttled"}, status=429
            )
            response["Retry-After"] = str(ceil(throttle.wait() or 60))
            return response
    return admin.site.login(request)
