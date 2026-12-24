import json
import logging

import pytest
from django.db import OperationalError, connection

from config.logging import JsonFormatter


def request_lines(caplog):
    return [r for r in caplog.records if r.name == "seatlock.request"]


@pytest.mark.django_db
def test_response_has_a_request_id(client):
    generated = client.get("/api/events")["X-Request-ID"]
    assert len(generated) == 32
    kept = client.get("/api/events", headers={"X-Request-ID": "abc-123"})["X-Request-ID"]
    assert kept == "abc-123"
    for bad in ["x" * 65, "a b", '{"injected": 1}']:
        assert client.get("/api/events", headers={"X-Request-ID": bad})["X-Request-ID"] != bad


@pytest.mark.django_db
def test_one_log_line_per_request(attendee, client, caplog):
    credentials = {"email": attendee.email, "password": "s3cure-pass-91"}
    access = client.post("/api/auth/login", credentials, format="json").json()["access"]
    caplog.clear()
    with caplog.at_level(logging.INFO, logger="seatlock.request"):
        client.get("/api/auth/me", headers={"Authorization": f"Bearer {access}"})
    [record] = request_lines(caplog)
    line = json.loads(JsonFormatter().format(record))
    assert line["method"] == "GET" and line["path"] == "/api/auth/me" and line["status"] == 200
    assert line["user_id"] == attendee.id and line["duration_ms"] >= 0 and line["request_id"]


@pytest.mark.django_db
def test_logs_hold_no_secrets(attendee, client, caplog):
    credentials = {"email": attendee.email, "password": "s3cure-pass-91"}
    with caplog.at_level(logging.DEBUG):
        access = client.post("/api/auth/login", credentials, format="json").json()["access"]
        client.get("/api/auth/me", headers={"Authorization": f"Bearer {access}"})
    # Every logger, not only the request line.
    assert request_lines(caplog)
    text = "\n".join(JsonFormatter().format(r) for r in caplog.records)
    for secret in [credentials["password"], access, attendee.email]:
        assert secret not in text


@pytest.mark.django_db
def test_healthz_uses_no_database(client, django_assert_num_queries):
    with django_assert_num_queries(0):
        assert client.get("/healthz").status_code == 200


@pytest.mark.django_db
def test_readyz(client, monkeypatch):
    assert client.get("/readyz").status_code == 200

    def down():
        raise OperationalError("database down")

    monkeypatch.setattr(connection, "cursor", down)
    response = client.get("/readyz")
    assert response.status_code == 503 and response.json()["code"] == "unavailable"
