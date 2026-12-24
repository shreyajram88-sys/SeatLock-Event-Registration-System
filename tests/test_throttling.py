import logging

import pytest
from django.core.cache import cache

from config.cache import caches_for

pytestmark = pytest.mark.django_db


def login(client, **kwargs):
    body = {"email": "nobody@example.com", "password": "wrong-password"}
    return client.post("/api/auth/login", body, format="json", **kwargs)


def test_eleventh_login_in_a_minute_is_429(client):
    assert {login(client).status_code for _ in range(10)} == {401}
    response = login(client)
    assert response.status_code == 429 and response.json()["code"] == "throttled"
    assert int(response["Retry-After"]) > 0


def test_forged_forwarded_for_shares_the_limit(client):
    codes = [
        login(client, headers={"X-Forwarded-For": f"10.0.0.{i}"}).status_code for i in range(11)
    ]
    assert codes[-1] == 429


def test_sixth_sign_up_in_a_minute_is_429(client):
    codes = [client.post("/api/auth/register", {}, format="json").status_code for _ in range(6)]
    assert codes == [400] * 5 + [429]


def test_anonymous_reads_and_users_have_separate_limits(client, as_user, attendee):
    for _ in range(120):
        client.get("/api/events")
    assert client.get("/api/events").status_code == 429
    assert as_user(attendee).get("/api/events").status_code == 200


def test_can_be_switched_off(client, settings):
    settings.RATE_LIMITS_ENABLED = False
    assert {login(client).status_code for _ in range(12)} == {401}


def test_broken_cache_allows_the_request(client, monkeypatch, caplog):
    def down(*args, **kwargs):
        raise ConnectionError("redis down")

    monkeypatch.setattr(type(cache._connections["default"]), "get", down)
    with caplog.at_level(logging.WARNING, logger="seatlock"):
        assert client.get("/api/events").status_code == 200
    assert any("rate limit" in r.getMessage() for r in caplog.records)


def test_health_checks_are_not_throttled(client):
    assert {client.get("/healthz").status_code for _ in range(150)} == {200}


def test_redis_cache_gives_up_quickly():
    options = caches_for("redis://localhost:6379/1")["default"]["OPTIONS"]
    assert options["socket_connect_timeout"] <= 1 and options["socket_timeout"] <= 1
    assert options["retry"]._retries == 0
