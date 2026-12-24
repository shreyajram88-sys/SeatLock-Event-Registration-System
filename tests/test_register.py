from datetime import timedelta

import pytest
from django.utils import timezone

from registrations.models import Registration

pytestmark = pytest.mark.django_db


def register(api, event):
    return api.post(f"/api/events/{event.pk}/register")


def test_register_takes_a_seat(as_user, attendee, make_event):
    event = make_event(capacity=2)
    response = register(as_user(attendee), event)
    assert response.status_code == 201
    assert response.json()["status"] == "confirmed"
    assert response.json()["event"]["id"] == event.pk
    event.refresh_from_db()
    assert event.confirmed_count == 1


def test_registering_twice_is_409(as_user, attendee, make_event):
    event = make_event(capacity=1)
    api = as_user(attendee)
    register(api, event)
    response = register(api, event)
    assert response.status_code == 409 and response.json()["code"] == "already_registered"
    assert Registration.objects.count() == 1


def test_full_event_is_409(as_user, attendee, organizer, make_event):
    event = make_event(capacity=1)
    register(as_user(organizer), event)
    response = register(as_user(attendee), event)
    assert response.status_code == 409 and response.json()["code"] == "event_full"


@pytest.mark.parametrize("closed", ["cancelled", "started"])
def test_closed_event_is_409(as_user, attendee, make_event, closed):
    overrides = (
        {"status": "cancelled"}
        if closed == "cancelled"
        else {"date_time": timezone.now() - timedelta(minutes=1)}
    )
    response = register(as_user(attendee), make_event(**overrides))
    assert response.status_code == 409 and response.json()["code"] == "event_closed"
    assert Registration.objects.count() == 0


def test_anonymous_is_401(client, make_event):
    assert register(client, make_event()).status_code == 401


@pytest.mark.parametrize("pk", [999999, 99999999999999999999])
def test_unknown_event_is_404(as_user, attendee, pk):
    assert as_user(attendee).post(f"/api/events/{pk}/register").status_code == 404
