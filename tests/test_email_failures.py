"""What happens to email when the mail server or Redis misbehaves."""

import pytest
from django.conf import settings
from django.core import mail

from notifications import services
from notifications.models import OutboxMessage
from notifications.services import enqueue, send_pending


def test_a_silent_mail_server_times_out():
    assert 0 < settings.EMAIL_TIMEOUT <= 30


def test_a_silent_redis_times_out():
    # Above Celery's own 1 second blocking read, or an idle worker would time out.
    assert 1 < settings.CELERY_BROKER_TRANSPORT_OPTIONS["socket_timeout"] <= 10


def test_worker_never_stops_reconnecting():
    assert settings.CELERY_BROKER_CONNECTION_MAX_RETRIES is None


@pytest.mark.django_db
def test_newer_email_waits_for_an_older_one_being_retried(attendee, make_event, monkeypatch):
    event = make_event()
    real = services.send_mail

    def down(*args, **kwargs):
        raise OSError("mail server down")

    enqueue("registration_confirmed", [attendee.id], event)
    monkeypatch.setattr(services, "send_mail", down)
    send_pending()
    monkeypatch.setattr(services, "send_mail", real)
    enqueue("event_cancelled", [attendee.id], event)

    assert send_pending() == 0, "the cancellation overtook the confirmation"
    OutboxMessage.objects.update(next_attempt_at=event.created_at)
    assert send_pending() == 2
    assert [m.subject.split(":")[0] for m in mail.outbox] == ["You're in", "Event cancelled"]


@pytest.mark.django_db
def test_an_abandoned_email_does_not_hold_back_later_ones(attendee, make_event):
    event = make_event()
    enqueue("registration_confirmed", [attendee.id], event)
    OutboxMessage.objects.update(attempts=services.MAX_ATTEMPTS)
    enqueue("event_cancelled", [attendee.id], event)
    assert send_pending() == 1
