"""Regressions found by the phase 5 review."""

import logging

import pytest
from django.conf import settings


def test_queueing_a_task_does_not_retry_a_dead_redis():
    assert settings.CELERY_BROKER_TRANSPORT_OPTIONS["max_retries"] == 0


@pytest.mark.django_db
def test_request_line_counts_forwarding_hops_without_logging_them(client, caplog):
    with caplog.at_level(logging.INFO, logger="seatlock.request"):
        client.get("/api/events")
        client.get("/api/events", headers={"X-Forwarded-For": "203.0.113.7, 10.0.0.1"})
    plain, forwarded = [r for r in caplog.records if r.name == "seatlock.request"]
    assert (plain.forwarded_hops, forwarded.forwarded_hops) == (0, 2)
    assert "203.0.113.7" not in str(forwarded.__dict__.get("message"))


@pytest.mark.django_db
def test_bad_host_is_json_too(client):
    response = client.get("/api/events", headers={"Host": "evil.example.com"})
    assert response.status_code == 400 and response.json()["code"] == "bad_request"
