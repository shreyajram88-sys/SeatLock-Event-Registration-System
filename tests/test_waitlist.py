import pytest

from accounts.models import User
from registrations.models import Registration

pytestmark = pytest.mark.django_db


@pytest.fixture
def people(db):
    return [
        User.objects.create_user(email=f"w{i}@example.com", name=f"w{i}", password=None)
        for i in range(5)
    ]


def register(api, event):
    return api.post(f"/api/events/{event.pk}/register")


def states(event):
    rows = Registration.objects.filter(event=event).order_by("registered_at", "id")
    return [r.status for r in rows]


def test_full_event_waitlists(as_user, people, make_event):
    event = make_event(capacity=1)
    results = [register(as_user(u), event) for u in people[:3]]
    assert [r.json()["status"] for r in results] == ["confirmed", "waitlisted", "waitlisted"]
    assert {r.status_code for r in results} == {201}
    event.refresh_from_db()
    assert event.confirmed_count == 1


def test_cancel_promotes_the_longest_waiting(as_user, people, make_event):
    event = make_event(capacity=1)
    first = register(as_user(people[0]), event).json()["id"]
    register(as_user(people[1]), event)
    register(as_user(people[2]), event)
    as_user(people[0]).post(f"/api/registrations/{first}/cancel")
    assert states(event) == ["cancelled", "confirmed", "waitlisted"]
    event.refresh_from_db()
    assert event.confirmed_count == 1


def test_cancelling_a_waitlisted_place_promotes_nobody(as_user, people, make_event):
    event = make_event(capacity=1)
    register(as_user(people[0]), event)
    second = register(as_user(people[1]), event).json()["id"]
    register(as_user(people[2]), event)
    as_user(people[1]).post(f"/api/registrations/{second}/cancel")
    assert states(event) == ["confirmed", "cancelled", "waitlisted"]


def test_raising_capacity_promotes_before_newcomers(as_user, people, organizer, make_event):
    event = make_event(capacity=1)
    for u in people[:4]:
        register(as_user(u), event)
    as_user(organizer).patch(f"/api/events/{event.pk}", {"capacity": 3}, format="json")
    assert states(event) == ["confirmed", "confirmed", "confirmed", "waitlisted"]
    assert register(as_user(people[4]), event).json()["status"] == "waitlisted"


def test_waitlisted_user_cannot_register_again(as_user, people, make_event):
    event = make_event(capacity=1)
    register(as_user(people[0]), event)
    register(as_user(people[1]), event)
    assert register(as_user(people[1]), event).json()["code"] == "already_registered"
