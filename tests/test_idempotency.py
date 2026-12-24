import pytest

from registrations.models import IdempotencyKey, Registration

pytestmark = pytest.mark.django_db


def register(api, event, key):
    return api.post(f"/api/events/{event.pk}/register", HTTP_IDEMPOTENCY_KEY=key)


def test_retry_replays_the_first_response(as_user, attendee, make_event):
    event = make_event(capacity=1)
    api = as_user(attendee)
    first, again = register(api, event, "k1"), register(api, event, "k1")
    assert (first.status_code, again.status_code) == (201, 201)
    assert first.json() == again.json()
    assert again["Idempotent-Replayed"] == "true" and "Idempotent-Replayed" not in first
    assert Registration.objects.count() == 1


def test_same_key_for_another_event_is_422(as_user, attendee, make_event):
    api = as_user(attendee)
    register(api, make_event(), "k1")
    response = register(api, make_event(), "k1")
    assert response.status_code == 422
    assert response.json()["code"] == "idempotency_key_reused"
    assert Registration.objects.count() == 1


def test_keys_are_per_user(as_user, attendee, organizer, make_event):
    event = make_event()
    register(as_user(attendee), event, "k1")
    response = register(as_user(organizer), event, "k1")
    assert response.status_code == 201 and Registration.objects.count() == 2


def test_failed_attempt_is_not_stored(as_user, attendee, organizer, make_event):
    event = make_event(capacity=1)
    holder = register(as_user(organizer), event, "a").json()["id"]
    assert register(as_user(attendee), event, "b").status_code == 409
    as_user(organizer).post(f"/api/registrations/{holder}/cancel")
    assert register(as_user(attendee), event, "b").status_code == 201


@pytest.mark.parametrize("key", ["", "x" * 256])
def test_bad_key_is_400(as_user, attendee, make_event, key):
    assert register(as_user(attendee), make_event(), key).status_code == 400
    assert IdempotencyKey.objects.count() == 0
