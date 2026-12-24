from datetime import timedelta

import pytest
from django.utils import timezone

from events.models import Event
from registrations.models import Registration

pytestmark = pytest.mark.django_db


def register(api, event):
    return api.post(f"/api/events/{event.pk}/register").json()["id"]


def cancel(api, pk):
    return api.post(f"/api/registrations/{pk}/cancel")


def test_lists_only_my_registrations_newest_first(as_user, attendee, organizer, make_event):
    first, second = make_event(title="first"), make_event(title="second")
    api = as_user(attendee)
    register(api, first)
    register(api, second)
    register(as_user(organizer), first)
    body = api.get("/api/registrations/me").json()
    assert body["count"] == 2
    assert [r["event"]["title"] for r in body["results"]] == ["second", "first"]


def test_list_does_not_query_per_row(as_user, attendee, make_event, django_assert_max_num_queries):
    api = as_user(attendee)
    for i in range(5):
        register(api, make_event(title=f"e{i}"))
    with django_assert_max_num_queries(2):
        assert len(api.get("/api/registrations/me").json()["results"]) == 5


def test_cancel_frees_one_seat_once(as_user, attendee, organizer, make_event):
    event = make_event(capacity=2)
    api = as_user(attendee)
    pk = register(api, event)
    register(as_user(organizer), event)
    for _ in range(2):
        response = cancel(api, pk)
        assert response.status_code == 200 and response.json()["status"] == "cancelled"
    event.refresh_from_db()
    assert event.confirmed_count == 1


def test_can_register_again_after_cancel(as_user, attendee, make_event):
    event = make_event(capacity=1)
    api = as_user(attendee)
    cancel(api, register(api, event))
    assert api.post(f"/api/events/{event.pk}/register").status_code == 201


@pytest.mark.parametrize("pk", [None, 999999, 99999999999999999999])
def test_others_and_unknown_are_404(as_user, attendee, organizer, make_event, pk):
    mine = register(as_user(attendee), make_event())
    assert cancel(as_user(organizer), mine if pk is None else pk).status_code == 404
    assert Registration.objects.get().status == "confirmed"


def test_cannot_cancel_after_start(as_user, attendee, make_event):
    event = make_event()
    api = as_user(attendee)
    pk = register(api, event)
    Event.objects.filter(pk=event.pk).update(date_time=timezone.now() - timedelta(minutes=1))
    assert cancel(api, pk).status_code == 409


def test_cancelling_the_event_cancels_registrations(as_user, attendee, organizer, make_event):
    event = make_event()
    pk = register(as_user(attendee), event)
    as_user(organizer).post(f"/api/events/{event.pk}/cancel")
    event.refresh_from_db()
    assert event.confirmed_count == 0
    assert Registration.objects.get(pk=pk).status == "cancelled"


def test_anonymous_is_401(client):
    assert client.get("/api/registrations/me").status_code == 401
