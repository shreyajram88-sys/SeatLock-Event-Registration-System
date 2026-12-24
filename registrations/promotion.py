from events.models import Event
from notifications.models import OutboxMessage
from notifications.services import enqueue
from registrations.models import Registration


def promote_waitlisted(event: Event) -> list[Registration]:
    """Give free seats to whoever has waited longest. The caller holds the event lock."""
    free = event.capacity - event.confirmed_count
    if free <= 0:
        return []
    waiting = list(
        Registration.objects.filter(event=event, status=Registration.Status.WAITLISTED)
        .order_by("registered_at", "id")[:free]
    )
    if not waiting:
        return []
    for registration in waiting:
        registration.status = Registration.Status.CONFIRMED
        registration.save(update_fields=["status", "updated_at"])
    event.confirmed_count += len(waiting)
    event.save(update_fields=["confirmed_count", "updated_at"])
    enqueue(OutboxMessage.Kind.WAITLIST_PROMOTED, [r.user_id for r in waiting], event)
    return waiting
