from datetime import timedelta

import pytest
from django.core import mail
from django.utils import timezone

from notifications.models import OutboxMessage
from notifications.services import enqueue, send_pending

pytestmark = pytest.mark.django_db


def kinds():
    return list(OutboxMessage.objects.order_by("id").values_list("kind", flat=True))


def test_each_change_queues_the_right_email(as_user, attendee, organizer, make_event):
    event = make_event(capacity=1)
    api = as_user(attendee)
    held = api.post(f"/api/events/{event.pk}/register").json()["id"]
    as_user(organizer).post(f"/api/events/{event.pk}/register")
    api.post(f"/api/registrations/{held}/cancel")
    as_user(organizer).post(f"/api/events/{event.pk}/cancel")
    assert kinds() == [
        "registration_confirmed",
        "registration_waitlisted",
        "registration_cancelled",
        "waitlist_promoted",
        "event_cancelled",
    ]


def test_rejected_request_queues_nothing(as_user, attendee, make_event):
    as_user(attendee).post(f"/api/events/{make_event(status='cancelled').pk}/register")
    assert kinds() == []


def test_send_pending_sends_once(attendee, make_event):
    enqueue("registration_confirmed", [attendee.id], make_event(title="Meetup"))
    assert send_pending() == 1 and send_pending() == 0
    [sent] = mail.outbox
    assert sent.to == [attendee.email] and "Meetup" in sent.subject


def test_title_with_line_breaks_still_sends(attendee, make_event):
    enqueue("registration_confirmed", [attendee.id], make_event(title="A\r\nBcc: x@example.com"))
    assert send_pending() == 1
    assert "\n" not in mail.outbox[0].subject and mail.outbox[0].to == [attendee.email]


def test_failure_is_retried_later_and_blocks_nobody(attendee, organizer, make_event, monkeypatch):
    import notifications.services as services

    real = services.send_mail

    def flaky(subject, body, sender, to, **kwargs):
        if to == [attendee.email]:
            raise OSError("mail server down")
        return real(subject, body, sender, to, **kwargs)

    monkeypatch.setattr(services, "send_mail", flaky)
    enqueue("registration_confirmed", [attendee.id, organizer.id], make_event())
    assert send_pending() == 1
    failed = OutboxMessage.objects.get(sent_at=None)
    assert failed.attempts == 1 and "mail server down" in failed.last_error
    assert failed.next_attempt_at > timezone.now() + timedelta(minutes=1)
    assert send_pending() == 0


def test_gives_up_after_five_attempts(attendee, make_event):
    enqueue("registration_confirmed", [attendee.id], make_event())
    OutboxMessage.objects.update(attempts=5)
    assert send_pending() == 0 and mail.outbox == []
