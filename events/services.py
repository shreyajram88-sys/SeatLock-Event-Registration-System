"""Changes to existing events.

Every change locks the event row first. Registration (phase 3) must take the same
lock, so that an edit and a registration can never interleave.
"""

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import APIException, ValidationError

from events.models import Event
from notifications.models import OutboxMessage
from notifications.services import enqueue
from registrations.models import Registration
from registrations.promotion import promote_waitlisted


class EventClosed(APIException):
    status_code = 409
    default_detail = "This event is cancelled or has already started."
    default_code = "event_closed"

    def __init__(self):
        super().__init__({"detail": self.default_detail, "code": self.default_code})


def lock_event(event_id: int) -> Event:
    return Event.objects.select_for_update().get(pk=event_id)


def update_event(*, event_id: int, changes: dict) -> Event:
    with transaction.atomic():
        event = lock_event(event_id)
        if event.status == Event.Status.CANCELLED or event.date_time <= timezone.now():
            raise EventClosed()
        if changes.get("capacity", event.capacity) < event.confirmed_count:
            raise ValidationError(
                {"capacity": [f"{event.confirmed_count} seats are already confirmed."]}
            )
        moved = any(
            field in changes and changes[field] != getattr(event, field)
            for field in ("date_time", "location")
        )
        for field, value in changes.items():
            setattr(event, field, value)
        # Naming the fields keeps confirmed_count out of the UPDATE.
        event.save(update_fields=[*changes, "updated_at"])
        if moved:
            # Before promotion, so someone promoted now gets one email, not two.
            user_ids = Registration.objects.filter(
                event=event,
                status__in=[Registration.Status.CONFIRMED, Registration.Status.WAITLISTED],
            ).values_list("user_id", flat=True)
            enqueue(OutboxMessage.Kind.EVENT_UPDATED, list(user_ids), event)
        if "capacity" in changes:
            promote_waitlisted(event)
    return event


def cancel_event(*, event_id: int) -> Event:
    with transaction.atomic():
        event = lock_event(event_id)
        if event.status == Event.Status.CANCELLED:
            return event
        if event.date_time <= timezone.now():
            raise EventClosed()
        event.status = Event.Status.CANCELLED
        event.confirmed_count = 0
        event.save(update_fields=["status", "confirmed_count", "updated_at"])
        # Bulk updates skip auto_now, so updated_at is set here.
        active = Registration.objects.filter(
            event=event,
            status__in=[Registration.Status.CONFIRMED, Registration.Status.WAITLISTED],
        )
        # Read the recipients before the update removes them from this filter.
        user_ids = list(active.values_list("user_id", flat=True))
        active.update(status=Registration.Status.CANCELLED, updated_at=timezone.now())
        enqueue(OutboxMessage.Kind.EVENT_CANCELLED, user_ids, event)
    return event
