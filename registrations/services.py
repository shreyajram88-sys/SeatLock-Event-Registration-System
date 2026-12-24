"""Seat changes. Each runs in one transaction that locks the event row first."""

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import APIException

from events.models import Event
from events.services import EventClosed, lock_event
from notifications.models import OutboxMessage
from notifications.services import enqueue
from registrations.models import Registration
from registrations.promotion import promote_waitlisted

ACTIVE = [Registration.Status.CONFIRMED, Registration.Status.WAITLISTED]


class Conflict(APIException):
    status_code = 409

    def __init__(self):
        super().__init__({"detail": self.default_detail, "code": self.default_code})


class AlreadyRegistered(Conflict):
    default_detail = "You are already registered for this event."
    default_code = "already_registered"


def register(*, user_id: int, event_id: int) -> Registration:
    with transaction.atomic():
        # Everything below is decided from the locked row, so no one else can
        # take the seat between the check and the insert.
        event = lock_event(event_id)
        if event.status == Event.Status.CANCELLED or event.date_time <= timezone.now():
            raise EventClosed()
        if Registration.objects.filter(user_id=user_id, event=event, status__in=ACTIVE).exists():
            raise AlreadyRegistered()
        full = event.confirmed_count >= event.capacity
        registration = Registration.objects.create(
            user_id=user_id,
            event=event,
            status=Registration.Status.WAITLISTED if full else Registration.Status.CONFIRMED,
        )
        if not full:
            event.confirmed_count += 1
            event.save(update_fields=["confirmed_count", "updated_at"])
        kind = (
            OutboxMessage.Kind.REGISTRATION_WAITLISTED
            if full
            else OutboxMessage.Kind.REGISTRATION_CONFIRMED
        )
        enqueue(kind, [user_id], event)
    return registration


def cancel_registration(*, user_id: int, registration_id: int) -> Registration:
    with transaction.atomic():
        # Unlocked read, only to learn which event to lock. Raises if not the caller's.
        mine = Registration.objects.filter(user_id=user_id)
        event = lock_event(mine.values_list("event_id", flat=True).get(pk=registration_id))
        registration = mine.select_for_update().get(pk=registration_id)
        if registration.status == Registration.Status.CANCELLED:
            return registration
        if event.date_time <= timezone.now():
            raise EventClosed()
        was_confirmed = registration.status == Registration.Status.CONFIRMED
        registration.status = Registration.Status.CANCELLED
        registration.save(update_fields=["status", "updated_at"])
        enqueue(OutboxMessage.Kind.REGISTRATION_CANCELLED, [user_id], event)
        if was_confirmed:
            event.confirmed_count -= 1
            event.save(update_fields=["confirmed_count", "updated_at"])
            promote_waitlisted(event)
    return registration
