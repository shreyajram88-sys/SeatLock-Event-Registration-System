"""Make a request safe to retry: the same key returns the first successful answer."""

import hashlib
from collections.abc import Callable

from django.db import IntegrityError, transaction
from rest_framework.exceptions import APIException, ValidationError

from registrations.models import IdempotencyKey

MAX_KEY_LENGTH = 255


class KeyReused(APIException):
    status_code = 422
    default_detail = "This Idempotency-Key was already used for a different request."
    default_code = "idempotency_key_reused"

    def __init__(self):
        super().__init__({"detail": self.default_detail, "code": self.default_code})


def fingerprint_of(request) -> str:
    return hashlib.sha256(f"{request.method} {request.path}".encode()).hexdigest()


def run_idempotent(
    *,
    user_id: int,
    key: str,
    fingerprint: str,
    operation: Callable[[], tuple[int, dict]],
) -> tuple[int, dict, bool]:
    """Return (status, body, replayed)."""
    if not 1 <= len(key) <= MAX_KEY_LENGTH or "\x00" in key:
        raise ValidationError({"Idempotency-Key": [f"Use 1 to {MAX_KEY_LENGTH} characters."]})

    with transaction.atomic():
        try:
            # A second request with this key waits here until the first one commits.
            with transaction.atomic():
                record = IdempotencyKey.objects.create(
                    user_id=user_id, key=key, request_hash=fingerprint
                )
        except IntegrityError:
            record = IdempotencyKey.objects.get(user_id=user_id, key=key)
            if record.request_hash != fingerprint:
                raise KeyReused() from None
            return record.response_status, record.response_body, True

        # If this raises, the key row rolls back too, so a retry is evaluated again.
        status, body = operation()
        record.response_status = status
        record.response_body = body
        record.save(update_fields=["response_status", "response_body"])
    return status, body, False
