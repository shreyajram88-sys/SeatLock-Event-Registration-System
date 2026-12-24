"""One error shape, plus gaps left over from earlier phases."""

import logging

import pytest

from events import views as event_views
from notifications import services
from notifications.models import OutboxMessage
from notifications.services import enqueue, send_pending
from notifications.tasks import send_pending_emails

pytestmark = pytest.mark.django_db


def sign_up(client, **overrides):
    body = {"name": "A", "email": "a@example.com", "password": "s3cure-pass-91"}
    return client.post("/api/auth/register", {**body, **overrides}, format="json")


def test_validation_error_shape(client):
    response = sign_up(client, email="nope")
    body = response.json()
    assert response.status_code == 400
    assert set(body) == {"detail", "code", "errors"} and body["code"] == "invalid"
    assert "email" in body["errors"]


def test_auth_and_not_found_shape(client):
    unauthenticated = client.get("/api/auth/me")
    assert unauthenticated.status_code == 401
    assert unauthenticated.json()["code"] == "not_authenticated"
    for path in ["/api/events/999999", "/api/nope"]:
        response = client.get(path)
        assert response.status_code == 404
        assert response.json()["code"] == "not_found" and response.json()["detail"]


def test_bad_token_shape(client):
    response = client.get("/api/auth/me", headers={"Authorization": "Bearer nonsense"})
    assert response.status_code == 401
    assert set(response.json()) == {"detail", "code"}


def test_crash_is_json_without_detail(client, monkeypatch):
    def boom(self):
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr(event_views.EventListView, "get_queryset", boom)
    client.raise_request_exception = False
    response = client.get("/api/events")
    assert response.status_code == 500 and response.json()["code"] == "server_error"
    assert b"secret internal detail" not in response.content


def test_refresh_for_deleted_user_is_401(client, attendee):
    credentials = {"email": attendee.email, "password": "s3cure-pass-91"}
    refresh = client.post("/api/auth/login", credentials, format="json").json()["refresh"]
    attendee.delete()
    response = client.post("/api/auth/refresh", {"refresh": refresh}, format="json")
    assert response.status_code == 401


def test_email_over_254_after_lowercasing_is_400(client):
    # "İ" lowercases to two characters.
    email = "İ" * 60 + "@" + ".".join(["İ" * 60] * 3) + ".com"
    response = sign_up(client, email=email)
    assert response.status_code == 400 and "email" in response.json()["errors"]


@pytest.mark.parametrize("path", ["/api/auth/register", "/api/auth/login"])
def test_non_object_body_is_400(client, path):
    assert client.post(path, [1, 2], format="json").status_code == 400


def test_description_over_5000_is_400(as_user, organizer, make_event):
    url = f"/api/events/{make_event().pk}"
    response = as_user(organizer).patch(url, {"description": "x" * 5001}, format="json")
    assert response.status_code == 400 and "description" in response.json()["errors"]


def test_date_or_location_change_emails_active_registrants(
    as_user, attendee, organizer, make_event
):
    event = make_event()
    as_user(attendee).post(f"/api/events/{event.pk}/register")
    OutboxMessage.objects.all().delete()
    url = f"/api/events/{event.pk}"
    as_user(organizer).patch(url, {"title": "New title"}, format="json")
    as_user(organizer).patch(url, {"location": event.location}, format="json")
    assert not OutboxMessage.objects.exists()
    as_user(organizer).patch(url, {"location": "Bengaluru"}, format="json")
    [message] = OutboxMessage.objects.all()
    assert message.kind == "event_updated" and message.recipient == attendee
    assert send_pending() == 1


def test_nul_in_send_error_is_recorded_and_logged(attendee, make_event, monkeypatch, caplog):
    def down(*args, **kwargs):
        raise OSError(f"bad\x00reply for {attendee.email}")

    monkeypatch.setattr(services, "send_mail", down)
    enqueue("registration_confirmed", [attendee.id], make_event())
    with caplog.at_level(logging.WARNING, logger="notifications"):
        send_pending()
        OutboxMessage.objects.update(attempts=4, next_attempt_at="2020-01-01T00:00:00Z")
        send_pending()
    assert OutboxMessage.objects.get().attempts == 5
    records = [r for r in caplog.records if r.name.startswith("notifications")]
    assert [r.levelname for r in records] == ["WARNING", "ERROR"]
    assert all(attendee.email not in r.getMessage() for r in records)


def test_one_task_run_drains_past_100(attendee, make_event):
    event = make_event()
    for _ in range(150):
        enqueue("registration_confirmed", [attendee.id], event)
    assert send_pending_emails() == 150
