import time

from celery import shared_task

from notifications.services import send_pending

DRAIN_SECONDS = 60


@shared_task
def send_pending_emails() -> int:
    """Send batches until none are left to send, or a minute has passed."""
    deadline = time.monotonic() + DRAIN_SECONDS
    total = 0
    while sent := send_pending():
        total += sent
        if time.monotonic() >= deadline:
            break
    return total
