# SeatLock Phase 3 (Registration core) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** People can register for events, see and cancel their registrations, and retry safely, with stress tests proving no seat is ever oversold.

**Architecture:** All seat changes live in `registrations/services.py` and `events/services.py`. Each runs in one transaction that locks the event row first (`lock_event`), then touches registrations. Idempotency keys are written in the same transaction as the work they guard.

**Tech Stack:** unchanged (PostgreSQL at its default READ COMMITTED isolation).

**Spec:** `docs/superpowers/specs/2026-12-24-seatlock-design.md`

## Global Constraints

- Work on branch `phase-3-registration`, cut from `main`.
- Commit messages carry **no attribution or co-author lines**.
- No trailing slashes in URLs. PostgreSQL only.
- No new packages.
- Lock order everywhere: idempotency key, then event row, then registration rows.
- `confirmed_count` always equals the number of `confirmed` registrations, and never exceeds `capacity`.
- `python manage.py spectacular --validate --fail-on-warn` and `makemigrations --check` stay clean.

## Decisions made in this plan

- **Cancelling an event cancels all its active registrations** in the same transaction and sets `confirmed_count` to 0. This settles the point left open in Phase 2.
- A full event returns 409 (the waitlist is Phase 4).
- Registrations can't be cancelled once the event has started.
- Repeating a cancel returns 200 and changes nothing.
- `Idempotency-Key` is optional, 1 to 255 characters. Only successful results are stored, so a failed attempt is re-evaluated on retry.
- Reusing a key for a different request returns 422.
- Organizers may register for any event, including their own.
- Left for Phase 5: deleting old idempotency keys.

## Review Focus

1. Many users racing for the last seats: exactly `capacity` succeed, the rest get 409, none get 500 (Task 4).
2. A double-click or network retry: one registration, never a 500 (Tasks 3 and 4).
3. Reading or cancelling someone else's registration: never visible, cancel returns 404 (Task 2).
4. Cancel, event cancel or capacity cut racing with registration: the count invariant holds (Task 4).
5. Cancelling twice: the seat is released only once (Task 2).

## API contract

| Method and path | Who | Success | Errors |
|---|---|---|---|
| `POST /api/events/{id}/register` | logged in | 201 | 404; 409 `event_closed`, `already_registered`, `event_full` |
| `GET /api/registrations/me` | logged in | 200, paginated, newest first | |
| `POST /api/registrations/{id}/cancel` | owner | 200 | 404; 409 `event_closed` |

Registration response: `{id, status, registered_at, event: {id, title, date_time, location, status}}`.
409 responses are `{detail, code}`.

---

### Task 1: Register for an event

**Files:**
- Create: `registrations/services.py`, `registrations/serializers.py`, `registrations/views.py`, `registrations/urls.py`
- Modify: `events/services.py` (rename `_lock` to `lock_event`; `EventClosed` includes `code`), `config/urls.py`
- Test: `tests/test_register.py`

**Interfaces:**
- Consumes: `events.services.lock_event(event_id: int) -> Event`, `EventClosed`.
- Produces: `register(*, user_id: int, event_id: int) -> Registration`; exceptions `AlreadyRegistered`, `EventFull` (status 409, codes as above); `RegistrationSerializer` (the response shape); `RegisterView`.

- [ ] **Step 1: Write the failing tests**

```python
from datetime import timedelta
import pytest
from django.utils import timezone
from registrations.models import Registration

pytestmark = pytest.mark.django_db

def register(api, event):
    return api.post(f"/api/events/{event.pk}/register")

def test_register_takes_a_seat(as_user, attendee, make_event):
    event = make_event(capacity=2)
    response = register(as_user(attendee), event)
    assert response.status_code == 201
    assert response.json()["status"] == "confirmed"
    assert response.json()["event"]["id"] == event.pk
    event.refresh_from_db()
    assert event.confirmed_count == 1

def test_registering_twice_is_409(as_user, attendee, make_event):
    event = make_event(capacity=1)
    api = as_user(attendee)
    register(api, event)
    response = register(api, event)
    assert response.status_code == 409 and response.json()["code"] == "already_registered"
    assert Registration.objects.count() == 1

def test_full_event_is_409(as_user, attendee, organizer, make_event):
    event = make_event(capacity=1)
    register(as_user(organizer), event)
    response = register(as_user(attendee), event)
    assert response.status_code == 409 and response.json()["code"] == "event_full"

@pytest.mark.parametrize("closed", ["cancelled", "started"])
def test_closed_event_is_409(as_user, attendee, make_event, closed):
    overrides = ({"status": "cancelled"} if closed == "cancelled"
                 else {"date_time": timezone.now() - timedelta(minutes=1)})
    response = register(as_user(attendee), make_event(**overrides))
    assert response.status_code == 409 and response.json()["code"] == "event_closed"
    assert Registration.objects.count() == 0

def test_anonymous_is_401(client, make_event):
    assert register(client, make_event()).status_code == 401

@pytest.mark.parametrize("pk", [999999, 99999999999999999999])
def test_unknown_event_is_404(as_user, attendee, pk):
    assert as_user(attendee).post(f"/api/events/{pk}/register").status_code == 404
```

- [ ] **Step 2: Run and see them fail**

Run: `pytest tests/test_register.py -v`
Expected: FAIL with 404.

- [ ] **Step 3: Implement**

`register` runs in `transaction.atomic()`: lock the event, then check in this order: closed, already registered, full. Create the row, add 1 to `confirmed_count`, save with `update_fields=["confirmed_count", "updated_at"]`. The view uses `get_object_or_404` for the event before calling the service.

- [ ] **Step 4: Run all tests**

Run: `pytest -v; ruff check .`
Expected: all pass.

- [ ] **Step 5: Commit**

```powershell
git add registrations events config tests/test_register.py docs; git commit -m "feat: register for events under a row lock"
```

---

### Task 2: View and cancel registrations

**Files:**
- Modify: `registrations/services.py`, `registrations/views.py`, `registrations/urls.py`, `events/services.py`
- Test: `tests/test_my_registrations.py`

**Interfaces:**
- Consumes: Task 1.
- Produces: `cancel_registration(*, user_id: int, registration_id: int) -> Registration`; `cancel_event` also cancels active registrations (signature unchanged).

- [ ] **Step 1: Write the failing tests**

```python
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
```

- [ ] **Step 2: Run and see them fail**

Run: `pytest tests/test_my_registrations.py -v`
Expected: FAIL with 404.

- [ ] **Step 3: Implement**

`cancel_registration` follows the lock order: find the registration filtered by `user_id` (404 if absent) to learn its event, lock the event, then re-read the registration with `select_for_update()`. Decide everything from the locked rows. In `cancel_event`, update active registrations in bulk, setting `updated_at` explicitly (bulk updates skip `auto_now`). The list uses `select_related("event")`, orders by `-registered_at, -id` and reuses `EventPagination`.

- [ ] **Step 4: Run all tests**

Run: `pytest -v; ruff check .`
Expected: all pass.

- [ ] **Step 5: Commit**

```powershell
git add registrations events tests/test_my_registrations.py; git commit -m "feat: view and cancel registrations"
```

---

### Task 3: Idempotency keys

**Files:**
- Create: `registrations/idempotency.py`, one migration
- Modify: `registrations/models.py`, `registrations/views.py`
- Test: `tests/test_idempotency.py`

**Interfaces:**
- Consumes: `register`, `RegistrationSerializer`.
- Produces: model `IdempotencyKey(user, key, request_hash, response_status, response_body, created_at)`, unique on `(user, key)` with name `idempotency_user_key_unique`; `run_idempotent(*, user_id: int, key: str, fingerprint: str, operation: Callable[[], tuple[int, dict]]) -> tuple[int, dict, bool]`, where the last value says the result was replayed. `KeyReused` (422).

- [ ] **Step 1: Write the failing tests**

```python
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
    assert register(api, make_event(), "k1").status_code == 422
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
```

- [ ] **Step 2: Run and see them fail**

Run: `pytest tests/test_idempotency.py -v`
Expected: FAIL, `IdempotencyKey` cannot be imported.

- [ ] **Step 3: Implement**

The fingerprint is a SHA-256 of method and path. `run_idempotent` opens one transaction, inserts the key row first, runs `operation`, then stores its status and body on the row. A concurrent request with the same key waits on the unique index; when its insert raises `IntegrityError` (catch only around the insert, inside its own savepoint), it reads the stored row and replays it, or raises `KeyReused` if the hash differs. If `operation` raises, the whole transaction rolls back, key included. A missing header skips all of this.

- [ ] **Step 4: Migrate and run all tests**

Run: `python manage.py makemigrations registrations; python manage.py migrate; pytest -v; ruff check .`
Expected: all pass.

- [ ] **Step 5: Commit**

```powershell
git add registrations tests/test_idempotency.py; git commit -m "feat: make registration safe to retry with idempotency keys"
```

---

### Task 4: Concurrency stress tests

**Files:**
- Test: `tests/test_concurrency.py`

**Interfaces:**
- Consumes: the public endpoints only.

- [ ] **Step 1: Write the tests**

```python
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import pytest
from django.db import connection
from rest_framework.test import APIClient
from accounts.models import User
from registrations.models import Registration

pytestmark = pytest.mark.django_db(transaction=True)

def users(n):
    return [User.objects.create_user(email=f"u{i}@example.com", name=f"u{i}", password=None)
            for i in range(n)]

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
    calls = [post(u, f"/api/registrations/{pk}/cancel") for u, pk in zip(everyone, held)]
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
```

- [ ] **Step 2: Run them against the finished code**

Run: `pytest tests/test_concurrency.py -v`
Expected: all pass.

- [ ] **Step 3: Prove the tests can fail**

Temporarily remove `select_for_update()` from `lock_event`, then run the same command.
Expected: at least `test_50_users_race_for_5_seats` FAILS. Save the failure summary for the README, restore the line, and rerun to green. If nothing fails, the tests aren't racing: fix them before going on.

- [ ] **Step 4: Check for flakiness**

Run: `1..5 | ForEach-Object { pytest tests/test_concurrency.py -q }`
Expected: five passing runs.

- [ ] **Step 5: Commit**

```powershell
git add tests/test_concurrency.py; git commit -m "test: stress registration with simultaneous requests"
```

---

### Task 5: API docs and README

**Files:**
- Modify: `registrations/views.py` (`extend_schema`, including the `Idempotency-Key` header), `tests/test_schema.py`, `README.md`

**Interfaces:**
- Consumes: all views above.

- [ ] **Step 1: Extend the failing schema test**

Add to the expected paths `/api/events/{id}/register`, `/api/registrations/me` and `/api/registrations/{id}/cancel`, and assert the register operation lists a header parameter named `Idempotency-Key`.

Run: `pytest tests/test_schema.py -v`
Expected: FAIL on the missing header parameter.

- [ ] **Step 2: Annotate the views**

- [ ] **Step 3: Update the README**

The status line, the three endpoints, the idempotency header, the rule about cancelled events, and a short section "How overselling is prevented": the lock, the lock order, the database backstops, and the measured result from Task 4 with and without the lock. Only numbers that were actually observed.

- [ ] **Step 4: Run every check**

Run: `python manage.py spectacular --validate --fail-on-warn --file "$env:TEMP\seatlock-schema.yml"; python manage.py makemigrations --check --dry-run; ruff check .; pytest -v`
Expected: all clean and passing.

- [ ] **Step 5: Commit**

```powershell
git add registrations tests/test_schema.py README.md; git commit -m "docs: document registration and overselling protection"
```

- [ ] **Step 6: Publish (needs the developer's go-ahead)**

Ask before merging into `main` and pushing. Done when the CI run is green.
