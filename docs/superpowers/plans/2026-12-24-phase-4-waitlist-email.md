# SeatLock Phase 4 (Waitlist and async email) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A full event puts people on a first-come waitlist that fills freed seats automatically, and every change is emailed in the background without being lost.

**Architecture:** Promotion happens inside the same transaction and event lock as whatever freed the seat. Emails are rows in an outbox table written in that transaction; a Celery task sends them, kicked after commit and swept every 30 seconds.

**Tech Stack:** adds `celery[redis]==5.7.0`, Redis 7 (Docker), a Dockerfile.

**Spec:** `docs/superpowers/specs/2026-12-24-seatlock-design.md`

## Global Constraints

- Work on branch `phase-4-waitlist`, cut from `main`.
- Commit messages carry **no attribution or co-author lines**.
- Lock order: idempotency key, event row, registration rows. Outbox rows are only inserted inside it.
- **Invariant:** if an upcoming active event has anyone waitlisted, `confirmed_count == capacity`.
- No paid email service. The default backend prints emails to the console.
- Tests must pass with no Redis running (CI has none).
- Email delivery is at-least-once: never claim exactly-once.

## Decisions made in this plan

- Registering for a full event returns 201 with `status: "waitlisted"`. The `event_full` error is removed.
- The queue is ordered by `registered_at`, then `id`.
- Raising capacity promotes waitlisted people in that same transaction.
- Emails are sent for: confirmed, waitlisted, promoted, cancelled by the user, event cancelled.
- A failed email is retried after 2, 4, 8 and 16 minutes, and abandoned after 5 attempts (kept in the table with its error).
- The API does not report a waitlist position.

## Review Focus

1. Redis is down: registering still returns 201 within a few seconds, and the email goes out later (Task 3).
2. An event title containing line breaks: its emails still send (Task 2).
3. Capacity raised while people wait: they get the seats before any newcomer (Task 1).
4. Simultaneous cancels and registrations: no seat stays empty while someone waits (Task 4).
5. One message that always fails does not block the others (Task 2).

---

### Task 1: Waitlist and promotion

**Files:**
- Create: `registrations/promotion.py`, `tests/test_waitlist.py`
- Modify: `registrations/services.py`, `registrations/views.py` (schema text), `events/services.py`, `tests/test_register.py`, `tests/test_idempotency.py`, `tests/test_concurrency.py`

**Interfaces:**
- Produces: `promote_waitlisted(event: Event) -> list[Registration]`. The caller must hold the event lock. It confirms the oldest waitlisted rows up to the free seats and saves `confirmed_count`, only if someone was promoted.

- [ ] **Step 1: Write the failing tests**

```python
import pytest
from registrations.models import Registration

pytestmark = pytest.mark.django_db

@pytest.fixture
def people(db):
    from accounts.models import User
    return [User.objects.create_user(email=f"w{i}@example.com", name=f"w{i}", password=None)
            for i in range(5)]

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
```

Update the old tests that expected `event_full`: `test_full_event_is_409` is replaced by the first test above; in `test_failed_attempt_is_not_stored` and `test_waiting_retries_recover_when_the_first_attempt_fails`, produce the failure with a cancelled event and with `AlreadyRegistered` respectively; in `test_50_users_race_for_5_seats` expect 50 responses of 201, 5 confirmed and 45 waitlisted.

- [ ] **Step 2: Run and see them fail**

Run: `pytest -v`
Expected: the new waitlist tests FAIL.

- [ ] **Step 3: Implement**

`register` creates a `waitlisted` row when `confirmed_count >= capacity`. `cancel_registration` calls `promote_waitlisted` after releasing a confirmed seat. `update_event` calls it when `capacity` is among the changes. Delete `EventFull` and its schema wording.

- [ ] **Step 4: Run all tests**

Run: `pytest -v; ruff check .`
Expected: all pass.

- [ ] **Step 5: Commit**

```powershell
git add registrations events tests docs; git commit -m "feat: add waitlist with automatic promotion"
```

---

### Task 2: Email outbox

**Files:**
- Create: `notifications/` app (`apps.py`, `models.py`, `services.py`, `emails.py`, migration), `tests/test_outbox.py`
- Modify: `config/settings.py`, `.env.example`, `registrations/services.py`, `registrations/promotion.py`, `events/services.py`

**Interfaces:**
- Consumes: Task 1.
- Produces: model `OutboxMessage(kind, recipient, context, created_at, next_attempt_at, sent_at, attempts, last_error)` with `Kind` values `registration_confirmed`, `registration_waitlisted`, `waitlist_promoted`, `registration_cancelled`, `event_cancelled`; `enqueue(kind: str, user_ids: list[int], event: Event) -> None`; `send_pending(limit: int = 100) -> int` (number sent); `render(message) -> tuple[str, str]` (subject, body).

- [ ] **Step 1: Write the failing tests**

```python
from datetime import timedelta
import pytest
from django.core import mail
from django.utils import timezone
from notifications.models import OutboxMessage
from notifications.services import enqueue, send_pending

pytestmark = pytest.mark.django_db

def kinds():
    return list(OutboxMessage.objects.order_by("id").values_list("kind", flat=True))

def test_each_change_queues_the_right_email(as_user, attendee, organizer, make_event):
    event = make_event(capacity=1)
    api = as_user(attendee)
    held = api.post(f"/api/events/{event.pk}/register").json()["id"]
    as_user(organizer).post(f"/api/events/{event.pk}/register")
    api.post(f"/api/registrations/{held}/cancel")
    as_user(organizer).post(f"/api/events/{event.pk}/cancel")
    assert kinds() == ["registration_confirmed", "registration_waitlisted",
                       "registration_cancelled", "waitlist_promoted", "event_cancelled"]

def test_rejected_request_queues_nothing(as_user, attendee, make_event):
    as_user(attendee).post(f"/api/events/{make_event(status='cancelled').pk}/register")
    assert kinds() == []

def test_send_pending_sends_once(attendee, make_event):
    enqueue("registration_confirmed", [attendee.id], make_event(title="Meetup"))
    assert send_pending() == 1 and send_pending() == 0
    [sent] = mail.outbox
    assert sent.to == [attendee.email] and "Meetup" in sent.subject

def test_title_with_line_breaks_still_sends(attendee, make_event):
    enqueue("registration_confirmed", [attendee.id], make_event(title="A\r\nBcc: x@example.com"))
    assert send_pending() == 1
    assert "\n" not in mail.outbox[0].subject and mail.outbox[0].to == [attendee.email]

def test_failure_is_retried_later_and_blocks_nobody(attendee, organizer, make_event, monkeypatch):
    import notifications.services as services
    real = services.send_mail
    def flaky(subject, body, sender, to, **kwargs):
        if to == [attendee.email]:
            raise OSError("mail server down")
        return real(subject, body, sender, to, **kwargs)
    monkeypatch.setattr(services, "send_mail", flaky)
    enqueue("registration_confirmed", [attendee.id, organizer.id], make_event())
    assert send_pending() == 1
    failed = OutboxMessage.objects.get(sent_at=None)
    assert failed.attempts == 1 and "mail server down" in failed.last_error
    assert failed.next_attempt_at > timezone.now() + timedelta(minutes=1)
    assert send_pending() == 0

def test_gives_up_after_five_attempts(attendee, make_event):
    enqueue("registration_confirmed", [attendee.id], make_event())
    OutboxMessage.objects.update(attempts=5)
    assert send_pending() == 0 and mail.outbox == []
```

- [ ] **Step 2: Run and see them fail**

Run: `pytest tests/test_outbox.py -v`
Expected: FAIL, no module `notifications`.

- [ ] **Step 3: Implement**

`context` stores the event title, start time and location at the moment of the change. `enqueue` uses `bulk_create`. Call it inside the existing transactions, never after them; for event cancellation, collect the user ids before the bulk update. `send_pending` handles one message per transaction, picked with `select_for_update(skip_locked=True, of=("self",))` where `sent_at` is null, `attempts < 5` and `next_attempt_at <= now`, so two workers never take the same row. Subjects collapse all whitespace to single spaces. `EMAIL_BACKEND` comes from the environment, defaulting to the console backend. Index `outbox_due_idx` on `next_attempt_at` where `sent_at` is null.

- [ ] **Step 4: Migrate and run all tests**

Run: `python manage.py makemigrations notifications; python manage.py migrate; pytest -v; ruff check .`
Expected: all pass.

- [ ] **Step 5: Commit**

```powershell
git add notifications config registrations events tests/test_outbox.py .env.example; git commit -m "feat: queue emails in a transactional outbox"
```

---

### Task 3: Celery, Redis and Docker

**Files:**
- Create: `config/celery.py`, `notifications/tasks.py`, `Dockerfile`, `.dockerignore`, `tests/test_dispatch.py`
- Modify: `config/__init__.py`, `config/settings.py`, `notifications/services.py`, `docker-compose.yml`, `requirements.txt`, `.env.example`, `tests/conftest.py`

**Interfaces:**
- Consumes: `send_pending`, `enqueue`.
- Produces: task `notifications.tasks.send_pending_emails()`.

- [ ] **Step 1: Write the failing tests**

In `tests/conftest.py`, add an autouse fixture `kick` that replaces `notifications.tasks.send_pending_emails.delay` with a mock and returns it, so no test needs Redis.

```python
import pytest

def register(api, event):
    return api.post(f"/api/events/{event.pk}/register")

@pytest.mark.django_db
def test_worker_is_kicked_only_after_commit(as_user, attendee, make_event, kick,
                                            django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        register(as_user(attendee), make_event())
        kick.assert_not_called()
    kick.assert_called_once()

@pytest.mark.django_db
def test_broker_failure_does_not_fail_the_request(as_user, attendee, make_event, kick,
                                                  django_capture_on_commit_callbacks):
    kick.side_effect = ConnectionError("redis down")
    with django_capture_on_commit_callbacks(execute=True):
        response = register(as_user(attendee), make_event())
    assert response.status_code == 201
```

- [ ] **Step 2: Run and see them fail**

Run: `pytest tests/test_dispatch.py -v`
Expected: FAIL, no module `notifications.tasks`.

- [ ] **Step 3: Implement**

Standard Django Celery app (`namespace="CELERY"`, `autodiscover_tasks`). Settings: `CELERY_BROKER_URL` from env (default `redis://localhost:6379/0`), `CELERY_TASK_PUBLISH_RETRY = False`, `CELERY_BROKER_TRANSPORT_OPTIONS = {"socket_connect_timeout": 1}`, `CELERY_TASK_IGNORE_RESULT = True`, a beat entry running the task every 30 seconds. `enqueue` registers the kick with `transaction.on_commit(..., robust=True)`. Compose gains `redis` (port `127.0.0.1:6379`), `api` (migrate, then runserver on `127.0.0.1:8000`) and `worker` (`celery -A config worker -B`), both built from the Dockerfile, reading `.env` with `POSTGRES_HOST=db` and the Redis URL overridden. `.dockerignore` excludes `.env`, `.git`, `.superpowers`.

- [ ] **Step 4: Run all tests**

Run: `pytest -v; ruff check .`
Expected: all pass with no Redis running.

- [ ] **Step 5: Verify end to end**

Run: `docker compose up -d --build --wait`, register a user and an event through `/api/docs`, then `docker compose logs worker`.
Expected: the confirmation email appears in the worker log.

Then `docker compose stop redis` and register another user.
Expected: 201 within about 5 seconds. After `docker compose start redis`, that email appears within a minute. If the request hangs, fix the publish timeouts before going on.

- [ ] **Step 6: Commit**

```powershell
git add config notifications tests Dockerfile .dockerignore docker-compose.yml requirements.txt .env.example; git commit -m "feat: send queued emails with Celery"
```

---

### Task 4: Concurrency proof and docs

**Files:**
- Modify: `tests/test_concurrency.py`, `README.md`

**Interfaces:**
- Consumes: all of the above.

- [ ] **Step 1: Strengthen the invariant and add the race**

Add to `assert_consistent`: if the event is active and anyone is waitlisted, `confirmed_count == capacity`. Add:

```python
def test_cancels_and_newcomers_never_leave_a_seat_empty(make_event):
    event = make_event(capacity=5)
    everyone = users(30)
    held = [post(u, f"/api/events/{event.pk}/register")().json()["id"] for u in everyone[:10]]
    calls = [post(u, f"/api/registrations/{pk}/cancel")
             for u, pk in zip(everyone[:5], held[:5], strict=True)]
    calls += [post(u, f"/api/events/{event.pk}/register") for u in everyone[10:]]
    assert all(r.status_code < 500 for r in race(calls))
    assert_consistent(event)
    assert event.confirmed_count == 5
    promoted = Registration.objects.filter(pk__in=held[5:], status="confirmed").count()
    assert promoted == 5
```

- [ ] **Step 2: Run, then prove it can fail**

Run: `pytest tests/test_concurrency.py -v`, five times.
Expected: all pass each time.

Then temporarily remove `select_for_update()` from `lock_event` and rerun.
Expected: the 50-user race FAILS. Restore and rerun to green.

- [ ] **Step 3: Update the README**

Waitlist rules, how emails work and their at-least-once guarantee, `docker compose up` instructions, and the stress table rewritten for waitlisting (confirmed seats with and without the lock, as actually observed).

- [ ] **Step 4: Run every check**

Run: `python manage.py spectacular --validate --fail-on-warn --file "$env:TEMP\seatlock-schema.yml"; python manage.py makemigrations --check --dry-run; ruff check .; pytest -v`
Expected: all clean and passing.

- [ ] **Step 5: Commit**

```powershell
git add tests README.md; git commit -m "test: prove the waitlist holds under concurrency"
```

- [ ] **Step 6: Publish (needs the developer's go-ahead)**

Ask before merging into `main` and pushing. Done when the CI run is green.
