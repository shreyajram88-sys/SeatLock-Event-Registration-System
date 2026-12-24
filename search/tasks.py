import time

from celery import shared_task

from search.services import embed_stale_events

DRAIN_SECONDS = 60


@shared_task
def embed_events() -> int:
    deadline = time.monotonic() + DRAIN_SECONDS
    total = 0
    while done := embed_stale_events():
        total += done
        if time.monotonic() >= deadline:
            break
    return total
