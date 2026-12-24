import logging
import re
import time
import uuid

from config.logging import request_id_var

logger = logging.getLogger("seatlock.request")

# An id from the client is echoed and logged, so it is restricted.
SAFE_ID = re.compile(r"[A-Za-z0-9-]{1,64}")


class RequestIdMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        incoming = request.headers.get("X-Request-ID", "")
        request_id = incoming if SAFE_ID.fullmatch(incoming) else uuid.uuid4().hex
        token = request_id_var.set(request_id)
        started = time.monotonic()
        try:
            response = self.get_response(request)
            user = getattr(request, "user", None)
            logger.info(
                "request",
                extra={
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.path,
                    "status": response.status_code,
                    "duration_ms": round((time.monotonic() - started) * 1000, 1),
                    "user_id": user.pk if user and user.is_authenticated else None,
                    # A count, not the addresses: used to set NUM_PROXIES.
                    "forwarded_hops": len(
                        [a for a in request.headers.get("X-Forwarded-For", "").split(",") if a]
                    ),
                },
            )
        finally:
            request_id_var.reset(token)
        response["X-Request-ID"] = request_id
        return response
