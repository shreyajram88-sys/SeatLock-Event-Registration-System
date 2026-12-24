"""Real simultaneous requests, each on its own database connection.

These need transaction=True: inside the usual test transaction, other
connections could not see the data and row locks would never be contended.
"""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.db import connection
from rest_framework.test import APIClient

from accounts.models import User
from registrations.models import Registration

pytestmark = pytest.mark.django_db(transaction=True)


def users(n):
    return [
        User.objects.create_user(email=f"u{i}@example.com", name=f"u{i}", password=None)
        for i in range(n)
    ]


def post(user, path, **headers):
    def call():
        api = APIClient()
        api.force_authenticate(user)
        return api.post(path, **headers)

    return call


def patch_capacity(user, event, capacity):
    def call():
        api = APIClient()
        api.force_authenticate(user)
        return api.patch(f"/api/events/{event.pk}", {"capacity": capacity}, format="json")

    return call


def race(calls):
    """Start every call at once, each on its own database connection."""
    barrier = Barrier(len(calls))

    def run(call):
        try:
            barrier.wait(timeout=10)
            return call()
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=len(calls)) as pool:
        return list(pool.map(run, calls))


def assert_consistent(event):
    event.refresh_from_db()
    confirmed = Registration.objects.filter(event=event, status="confirmed").count()
    assert event.confirmed_count == confirmed <= event.capacity


def test_50_users_race_for_5_seats(make_event):
    event = make_event(capacity=5)
    results = race([post(u, f"/api/events/{event.pk}/register") for u in users(50)])
    codes = [r.status_code for r in results]
    assert (codes.count(201), codes.count(409)) == (5, 45)
    assert_consistent(event)
    assert event.confirmed_count == 5


def test_one_user_clicking_20_times_gets_one_seat(make_event):
    event = make_event(capacity=5)
    [user] = users(1)
    codes = [r.status_code for r in race([post(user, f"/api/events/{event.pk}/register")] * 20)]
    assert (codes.count(201), codes.count(409)) == (1, 19)
    assert_consistent(event)


def test_20_retries_with_one_key_get_the_same_answer(make_event):
    event = make_event(capacity=5)
    [user] = users(1)
    call = post(user, f"/api/events/{event.pk}/register", HTTP_IDEMPOTENCY_KEY="k")
    results = race([call] * 20)
    assert {r.status_code for r in results} == {201}
    assert len({r.json()["id"] for r in results}) == 1
    assert Registration.objects.count() == 1


def test_cancel_racing_register(make_event):
    event = make_event(capacity=3)
    everyone = users(23)
    held = [post(u, f"/api/events/{event.pk}/register")().json()["id"] for u in everyone[:3]]
    calls = [post(u, f"/api/registrations/{pk}/cancel") for u, pk in zip(everyone[:3], held, strict=True)]
    calls += [post(u, f"/api/events/{event.pk}/register") for u in everyone[3:]]
    assert all(r.status_code < 500 for r in race(calls))
    assert_consistent(event)


def test_capacity_cut_racing_register(make_event, organizer):
    event = make_event(capacity=20)
    calls = [post(u, f"/api/events/{event.pk}/register") for u in users(20)]
    calls.insert(10, patch_capacity(organizer, event, 5))
    assert all(r.status_code < 500 for r in race(calls))
    assert_consistent(event)


def test_event_cancel_racing_register(make_event, organizer):
    event = make_event(capacity=20)
    calls = [post(u, f"/api/events/{event.pk}/register") for u in users(20)]
    calls.insert(10, post(organizer, f"/api/events/{event.pk}/cancel"))
    assert all(r.status_code < 500 for r in race(calls))
    assert Registration.objects.filter(event=event, status="confirmed").count() == 0
    assert_consistent(event)
