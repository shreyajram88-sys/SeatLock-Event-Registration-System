"""The transactional outbox. Delivery is at-least-once, never exactly-once."""

import logging
from datetime import timedelta

from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Exists, OuterRef
from django.utils import timezone

from events.models import Event
from notifications.emails import render
from notifications.models import OutboxMessage

MAX_ATTEMPTS = 5

logger = logging.getLogger(__name__)


def enqueue(kind: str, user_ids: list[int], event: Event) -> None:
    """Record emails. Call inside the transaction that made the change."""
    context = {
        "title": event.title,
        "date_time": event.date_time.isoformat(),
        "location": event.location,
    }
    OutboxMessage.objects.bulk_create(
        [OutboxMessage(kind=kind, recipient_id=user_id, context=context) for user_id in user_ids]
    )
    # Only once the change is really saved; a broker failure is logged, not raised.
    transaction.on_commit(_kick_worker, robust=True)


def _kick_worker() -> None:
    from notifications.tasks import send_pending_emails  # tasks imports this module

    send_pending_emails.delay()


def _send_one() -> bool | None:
    """Send the next due message. True: sent. False: failed. None: nothing due."""
    with transaction.atomic():
        # A retried "you're in" must not arrive after "event cancelled".
        older_unsent = OutboxMessage.objects.filter(
            recipient=OuterRef("recipient"),
            id__lt=OuterRef("id"),
            sent_at__isnull=True,
            attempts__lt=MAX_ATTEMPTS,
        )
        message = (
            # skip_locked lets several workers share the queue without doubling up.
            OutboxMessage.objects.select_for_update(skip_locked=True, of=("self",))
            .select_related("recipient")
            .filter(
                ~Exists(older_unsent),
                sent_at__isnull=True,
                attempts__lt=MAX_ATTEMPTS,
                next_attempt_at__lte=timezone.now(),
            )
            .order_by("id")
            .first()
        )
        if message is None:
            return None
        try:
            subject, body = render(message)
            send_mail(subject, body, None, [message.recipient.email])
        except Exception as error:  # Any failure must be recorded, not stop the queue.
            message.attempts += 1
            # PostgreSQL text can't hold NUL; saving one would block the queue.
            message.last_error = str(error).replace("\x00", "")[:1000]
            # The error text can contain an address, so only its type is logged.
            log = logger.error if message.attempts >= MAX_ATTEMPTS else logger.warning
            log(
                "email %s (%s) failed, attempt %s: %s",
                message.id,
                message.kind,
                message.attempts,
                type(error).__name__,
            )
            message.next_attempt_at = timezone.now() + timedelta(minutes=2**message.attempts)
            message.save(update_fields=["attempts", "last_error", "next_attempt_at"])
            return False
        message.sent_at = timezone.now()
        message.save(update_fields=["sent_at"])
        return True


def send_pending(limit: int = 100) -> int:
    sent = 0
    for _ in range(limit):
        result = _send_one()
        if result is None:
            break
        sent += result
    return sent
