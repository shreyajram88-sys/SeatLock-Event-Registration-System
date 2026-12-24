import pytest

from events.models import Event

pytestmark = pytest.mark.django_db
BODY = {
    "title": "Meetup",
    "location": "Chennai",
    "capacity": 50,
    "date_time": "2030-05-01T18:00:00+05:30",
}


def post(api, **over):
    return api.post("/api/events", {**BODY, **over}, format="json")


def test_organizer_creates_event_stored_in_utc(as_user, organizer):
    response = post(as_user(organizer))
    assert response.status_code == 201
    event = Event.objects.get()
    assert event.organizer == organizer
    assert event.date_time.isoformat() == "2030-05-01T12:30:00+00:00"
    assert response.json()["remaining_seats"] == 50


def test_attendee_is_403_and_anonymous_is_401(client, as_user, attendee):
    assert post(as_user(attendee)).status_code == 403
    assert post(client).status_code == 401
    assert Event.objects.count() == 0


def test_server_controlled_fields_are_ignored(as_user, organizer, attendee):
    post(as_user(organizer), confirmed_count=9, status="cancelled", organizer=attendee.pk)
    event = Event.objects.get()
    assert (event.confirmed_count, event.status, event.organizer_id) == (0, "active", organizer.pk)


@pytest.mark.parametrize(
    "field,value",
    [
        ("capacity", 0),
        ("capacity", -1),
        ("capacity", "abc"),
        ("capacity", 10**12),
        ("capacity", 100001),
        ("date_time", "2030-05-01T18:00:00"),
        ("date_time", "2030-05-01"),
        ("date_time", "2020-01-01T10:00:00Z"),
        ("date_time", "soon"),
        ("date_time", "2030-13-45T18:00:00Z"),
        ("title", ""),
        ("title", "x" * 201),
        ("location", "a\x00b"),
    ],
)
def test_invalid_values_are_400(as_user, organizer, field, value):
    response = post(as_user(organizer), **{field: value})
    assert response.status_code == 400 and field in response.json()["errors"]


@pytest.mark.parametrize("body", [{}, [], None])
def test_malformed_body_is_400(as_user, organizer, body):
    assert as_user(organizer).post("/api/events", body, format="json").status_code == 400
