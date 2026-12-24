from datetime import timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from accounts.models import User

pytestmark = pytest.mark.django_db


def patch(api, event, **body):
    return api.patch(f"/api/events/{event.pk}", body, format="json")


def cancel(api, event):
    return api.post(f"/api/events/{event.pk}/cancel")


def test_owner_edits_event(as_user, organizer, make_event):
    event = make_event()
    response = patch(as_user(organizer), event, title="New", capacity=30)
    assert response.status_code == 200 and response.json()["title"] == "New"
    assert response.json()["remaining_seats"] == 30


def test_only_the_owning_organizer_can_change(client, as_user, attendee, organizer, make_event):
    other = User.objects.create_user(
        email="other@example.com", name="other", password="s3cure-pass-91", role="organizer"
    )
    event = make_event()
    for act in (lambda api: patch(api, event, title="x"), lambda api: cancel(api, event)):
        assert act(client).status_code == 401
        assert act(as_user(attendee)).status_code == 403
        assert act(as_user(other)).status_code == 403
    organizer.role = "attendee"
    organizer.save()
    assert patch(as_user(organizer), event, title="x").status_code == 403
    event.refresh_from_db()
    assert (event.title, event.status) == ("Python Meetup", "active")


def test_capacity_cannot_drop_below_confirmed(as_user, organizer, make_event):
    event = make_event(capacity=10, confirmed_count=4)
    response = patch(as_user(organizer), event, capacity=3)
    assert response.status_code == 400 and "capacity" in response.json()["errors"]
    assert patch(as_user(organizer), event, capacity=4).status_code == 200


def test_edit_locks_the_row_and_never_writes_confirmed_count(as_user, organizer, make_event):
    event = make_event(confirmed_count=4)
    with CaptureQueriesContext(connection) as queries:
        patch(as_user(organizer), event, title="New", confirmed_count=0)
    sql = [q["sql"] for q in queries]
    assert any("FOR UPDATE" in s for s in sql)
    updates = [s for s in sql if s.startswith("UPDATE")]
    assert updates and not any("confirmed_count" in s for s in updates)


def test_cancel_is_repeatable(as_user, organizer, make_event):
    event = make_event()
    for _ in range(2):
        response = cancel(as_user(organizer), event)
        assert response.status_code == 200 and response.json()["status"] == "cancelled"


@pytest.mark.parametrize("closed", ["cancelled", "started"])
def test_closed_event_cannot_be_edited(as_user, organizer, make_event, closed):
    overrides = (
        {"status": "cancelled"}
        if closed == "cancelled"
        else {"date_time": timezone.now() - timedelta(hours=1)}
    )
    assert patch(as_user(organizer), make_event(**overrides), title="x").status_code == 409


def test_past_event_cannot_be_cancelled(as_user, organizer, make_event):
    event = make_event(date_time=timezone.now() - timedelta(hours=1))
    assert cancel(as_user(organizer), event).status_code == 409


def test_missing_event_is_404(as_user, organizer):
    assert as_user(organizer).patch("/api/events/999999", {}, format="json").status_code == 404
    assert as_user(organizer).post("/api/events/999999/cancel").status_code == 404


def test_put_is_not_allowed(as_user, organizer, make_event):
    event = make_event()
    response = as_user(organizer).put(f"/api/events/{event.pk}", {}, format="json")
    assert response.status_code == 405
