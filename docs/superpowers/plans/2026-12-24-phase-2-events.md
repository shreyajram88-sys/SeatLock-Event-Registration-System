# SeatLock Phase 2 (Events) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Anyone can browse and search upcoming events; organizers can create, edit and cancel their own; the API is documented with OpenAPI.

**Architecture:** DRF generic views in the `events` app. Reads go straight to the ORM. Changes to an existing event go through `events/services.py`, which locks the event row inside a transaction, so phase 3 registration can share the same lock order.

**Tech Stack:** Phase 1 stack plus `drf-spectacular==0.30.0`.

**Spec:** `docs/superpowers/specs/2026-12-24-seatlock-design.md`

## Global Constraints

- Work on branch `phase-2-events`, cut from `main`.
- Commit messages carry **no attribution or co-author lines**.
- No trailing slashes in URLs.
- PostgreSQL only. Datetimes are stored in UTC.
- Add to `requirements.txt`: `drf-spectacular==0.30.0`.
- Run tests with `$HOME\.venvs\seatlock` activated and `docker compose up -d --wait`.
- No model changes are expected: `manage.py makemigrations --check --dry-run` stays clean.

## Decisions made in this plan

- The list shows only active events that haven't started. A single event is visible by id even when past or cancelled.
- Responses show the organizer's `id` and `name`, never their email.
- Datetimes sent without a UTC offset are rejected, so a time typed in IST is never silently read as UTC.
- Capacity is 1 to 100000.
- A cancelled or started event can't be edited or cancelled again, except that repeating a cancel returns 200.
- A logged-in organizer editing someone else's event gets 403.
- Left for phase 3: what happens to registrations when an event is cancelled (none can exist yet).
- Left for phase 5: a search index, after `EXPLAIN ANALYZE`.

## Review Focus

1. A datetime without an offset: 400, not a silently shifted time (Task 2).
2. Capacity of 0, -1, `"abc"` or 10^12: 400, not 500 (Task 2).
3. A client sending `confirmed_count`, `organizer` or `status`: ignored (Tasks 2 and 3).
4. An absurdly large event id, or a NUL character in `search`: 404 or 200, never 500 (Task 1).
5. Editing an event must never overwrite `confirmed_count` (Task 3).

## API contract

| Method and path | Who | Success |
|---|---|---|
| `GET /api/events?search=&page=&page_size=` | anyone | 200, paginated |
| `GET /api/events/{id}` | anyone | 200 |
| `POST /api/events` | organizer | 201 |
| `PATCH /api/events/{id}` | owning organizer | 200 |
| `POST /api/events/{id}/cancel` | owning organizer | 200 |
| `GET /api/schema`, `GET /api/docs` | anyone | 200 |

Event response: `{id, title, description, date_time, location, capacity, remaining_seats, status, organizer: {id, name}}`.
Writable fields: `title`, `description` (optional), `date_time`, `location`, `capacity`.

---

### Task 1: List, search and detail

**Files:**
- Create: `events/serializers.py`, `events/views.py`, `events/urls.py`, `events/pagination.py`, `tests/conftest.py`
- Modify: `config/urls.py` (include `events.urls` under `api/`)
- Test: `tests/test_events_read.py`

**Interfaces:**
- Consumes: `Event`, `User` (phase 1).
- Produces: `EventSerializer` (read-only, the response shape above); `EventListView`, `EventDetailView`; fixtures `client`, `organizer`, `attendee`, `make_event(**overrides) -> Event`, `as_user(user) -> APIClient`.

- [ ] **Step 1: Write the fixtures**

`tests/conftest.py`:

```python
from datetime import timedelta
import pytest
from django.utils import timezone
from rest_framework.test import APIClient
from accounts.models import User
from events.models import Event

def _user(email, role):
    return User.objects.create_user(email=email, name=email.split("@")[0],
                                    password="s3cure-pass-91", role=role)

@pytest.fixture
def client():
    return APIClient()

@pytest.fixture
def organizer(db):
    return _user("org@example.com", "organizer")

@pytest.fixture
def attendee(db):
    return _user("att@example.com", "attendee")

@pytest.fixture
def make_event(organizer):
    def make(**overrides):
        fields = dict(title="Python Meetup", description="Talks", location="Chennai",
                      capacity=10, date_time=timezone.now() + timedelta(days=7),
                      organizer=organizer)
        return Event.objects.create(**{**fields, **overrides})
    return make

@pytest.fixture
def as_user():
    def make(user):
        api = APIClient()
        api.force_authenticate(user)
        return api
    return make
```

- [ ] **Step 2: Write the failing tests**

```python
from datetime import timedelta
import pytest
from django.utils import timezone

pytestmark = pytest.mark.django_db

def titles(response):
    return [e["title"] for e in response.json()["results"]]

def test_lists_upcoming_active_events_soonest_first(client, make_event):
    now = timezone.now()
    make_event(title="later", date_time=now + timedelta(days=9))
    make_event(title="soon", date_time=now + timedelta(days=1))
    make_event(title="past", date_time=now - timedelta(days=1))
    make_event(title="off", status="cancelled")
    assert titles(client.get("/api/events")) == ["soon", "later"]

@pytest.mark.parametrize("term", ["rust", "RUST", "workshop", "pune"])
def test_search_matches_title_description_location(client, make_event, term):
    make_event()
    make_event(title="Rust Night", description="A workshop", location="Pune")
    assert titles(client.get("/api/events", {"search": term})) == ["Rust Night"]

def test_pagination_defaults_to_20_and_caps_at_100(client, make_event):
    for i in range(101):
        make_event(title=f"e{i}")
    assert len(client.get("/api/events").json()["results"]) == 20
    assert len(client.get("/api/events", {"page_size": 500}).json()["results"]) == 100
    assert client.get("/api/events").json()["count"] == 101

def test_detail_shape_and_remaining_seats(client, make_event, organizer):
    event = make_event(capacity=10, confirmed_count=4)
    body = client.get(f"/api/events/{event.pk}").json()
    assert set(body) == {"id", "title", "description", "date_time", "location",
                         "capacity", "remaining_seats", "status", "organizer"}
    assert body["remaining_seats"] == 6
    assert body["organizer"] == {"id": organizer.pk, "name": organizer.name}

def test_detail_shows_cancelled_and_past_events(client, make_event):
    event = make_event(status="cancelled", date_time=timezone.now() - timedelta(days=1))
    assert client.get(f"/api/events/{event.pk}").status_code == 200

@pytest.mark.parametrize("path", ["/api/events/999999", "/api/events/99999999999999999999"])
def test_unknown_id_is_404(client, path):
    assert client.get(path).status_code == 404

def test_nul_in_search_is_not_a_server_error(client, make_event):
    make_event()
    assert client.get("/api/events", {"search": "a\x00b"}).status_code == 200

def test_list_does_not_query_per_event(client, make_event, django_assert_max_num_queries):
    for i in range(5):
        make_event(title=f"e{i}")
    with django_assert_max_num_queries(2):
        client.get("/api/events")

def test_anonymous_cannot_delete(client, make_event):
    assert client.delete(f"/api/events/{make_event().pk}").status_code in (401, 405)
```

- [ ] **Step 3: Run and see them fail**

Run: `pytest tests/test_events_read.py -v`
Expected: FAIL with 404 on `/api/events`.

- [ ] **Step 4: Implement**

`remaining_seats` is a method field (`capacity - confirmed_count`) with a return type hint. `EventPagination(PageNumberPagination)`: `page_size = 20`, `page_size_query_param = "page_size"`, `max_page_size = 100`. Search uses `SearchFilter` over `title`, `description`, `location`. Querysets use `select_related("organizer")`; the list orders by `date_time`, `id` and filters on request time, not import time. Both views allow anyone.

- [ ] **Step 5: Run all tests**

Run: `pytest -v; ruff check .`
Expected: all pass.

- [ ] **Step 6: Commit**

```powershell
git add events config/urls.py tests/conftest.py tests/test_events_read.py docs; git commit -m "feat: list, search and view events"
```

If `tests/test_auth_api.py` defines its own `client` fixture, leave it: the local one takes precedence.

---

### Task 2: Create events

**Files:**
- Create: `events/permissions.py`
- Modify: `events/serializers.py`, `events/views.py`
- Test: `tests/test_events_create.py`

**Interfaces:**
- Consumes: Task 1.
- Produces: `IsOrganizer` (authenticated and `role == "organizer"`); `EventWriteSerializer` with the writable fields; `POST /api/events` returns `EventSerializer` data.

- [ ] **Step 1: Write the failing tests**

```python
import pytest
from events.models import Event

pytestmark = pytest.mark.django_db
BODY = {"title": "Meetup", "location": "Chennai", "capacity": 50,
        "date_time": "2030-05-01T18:00:00+05:30"}

def post(api, **over):
    return api.post("/api/events", {**BODY, **over}, format="json")

def test_organizer_creates_event_stored_in_utc(as_user, organizer):
    response = post(as_user(organizer))
    assert response.status_code == 201
    event = Event.objects.get()
    assert event.organizer == organizer and event.date_time.isoformat() == "2030-05-01T12:30:00+00:00"
    assert response.json()["remaining_seats"] == 50

def test_attendee_is_403_and_anonymous_is_401(client, as_user, attendee):
    assert post(as_user(attendee)).status_code == 403
    assert post(client).status_code == 401
    assert Event.objects.count() == 0

def test_server_controlled_fields_are_ignored(as_user, organizer, attendee):
    post(as_user(organizer), confirmed_count=9, status="cancelled", organizer=attendee.pk)
    event = Event.objects.get()
    assert (event.confirmed_count, event.status, event.organizer_id) == (0, "active", organizer.pk)

@pytest.mark.parametrize("field,value", [
    ("capacity", 0), ("capacity", -1), ("capacity", "abc"), ("capacity", 10**12),
    ("capacity", 100001), ("date_time", "2030-05-01T18:00:00"), ("date_time", "2030-05-01"),
    ("date_time", "2020-01-01T10:00:00Z"), ("date_time", "soon"),
    ("title", ""), ("title", "x" * 201), ("location", "a\x00b")])
def test_invalid_values_are_400(as_user, organizer, field, value):
    response = post(as_user(organizer), **{field: value})
    assert response.status_code == 400 and field in response.json()

@pytest.mark.parametrize("body", [{}, [], None])
def test_malformed_body_is_400(as_user, organizer, body):
    assert as_user(organizer).post("/api/events", body, format="json").status_code == 400
```

- [ ] **Step 2: Run and see them fail**

Run: `pytest tests/test_events_create.py -v`
Expected: FAIL with 405.

- [ ] **Step 3: Implement**

`EventListView` becomes list-and-create with per-method permissions: GET anyone, POST `IsOrganizer`. `EventWriteSerializer`: `capacity` with `min_value=1, max_value=100000`; a `date_time` field that rejects input with no UTC offset and times not in the future.

- [ ] **Step 4: Run all tests**

Run: `pytest -v; ruff check .`
Expected: all pass.

- [ ] **Step 5: Commit**

```powershell
git add events tests/test_events_create.py; git commit -m "feat: let organizers create events"
```

---

### Task 3: Edit and cancel

**Files:**
- Create: `events/services.py`
- Modify: `events/permissions.py`, `events/views.py`, `events/urls.py`
- Test: `tests/test_events_manage.py`

**Interfaces:**
- Consumes: `EventWriteSerializer`, `IsOrganizer`.
- Produces: `IsEventOwner`; `update_event(*, event_id: int, changes: dict) -> Event`; `cancel_event(*, event_id: int) -> Event`; `EventClosed(APIException)` with status 409. Phase 3 relies on both services taking `select_for_update()` on the event row first.

- [ ] **Step 1: Write the failing tests**

```python
from datetime import timedelta
import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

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
    other = type(organizer).objects.create_user(
        email="other@example.com", name="other", password="s3cure-pass-91", role="organizer")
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
    assert response.status_code == 400 and "capacity" in response.json()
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

@pytest.mark.parametrize("closed", [{"status": "cancelled"}, {"date_time": "past"}])
def test_closed_event_cannot_be_edited(as_user, organizer, make_event, closed):
    if closed.get("date_time") == "past":
        closed = {"date_time": timezone.now() - timedelta(hours=1)}
    assert patch(as_user(organizer), make_event(**closed), title="x").status_code == 409

def test_past_event_cannot_be_cancelled(as_user, organizer, make_event):
    event = make_event(date_time=timezone.now() - timedelta(hours=1))
    assert cancel(as_user(organizer), event).status_code == 409

def test_put_is_not_allowed(as_user, organizer, make_event):
    event = make_event()
    assert as_user(organizer).put(f"/api/events/{event.pk}", {}, format="json").status_code == 405
```

- [ ] **Step 2: Run and see them fail**

Run: `pytest tests/test_events_manage.py -v`
Expected: FAIL with 405 and 404.

- [ ] **Step 3: Implement**

Views check ownership with `get_object()` (the organizer of an event never changes), then call a service. Each service runs in `transaction.atomic()`, re-reads the event with `select_for_update()`, checks state and capacity against that locked row, and saves with `update_fields` (changed fields plus `updated_at`). `PATCH` validates with `EventWriteSerializer(partial=True)`. Detail view: GET anyone; PATCH `IsOrganizer` and `IsEventOwner`.

- [ ] **Step 4: Run all tests**

Run: `pytest -v; ruff check .`
Expected: all pass.

- [ ] **Step 5: Commit**

```powershell
git add events tests/test_events_manage.py; git commit -m "feat: let organizers edit and cancel their events"
```

---

### Task 4: OpenAPI docs, CI and README

**Files:**
- Modify: `requirements.txt`, `config/settings.py`, `config/urls.py`, `accounts/views.py`, `events/views.py`, `.github/workflows/ci.yml`, `README.md`
- Test: `tests/test_schema.py`

**Interfaces:**
- Consumes: all views above.
- Produces: `GET /api/schema`, `GET /api/docs`.

- [ ] **Step 1: Write the failing tests**

```python
def test_schema_lists_the_api(client, db):
    response = client.get("/api/schema", HTTP_ACCEPT="application/vnd.oai.openapi+json")
    assert response.status_code == 200
    assert {"/api/auth/register", "/api/events", "/api/events/{id}",
            "/api/events/{id}/cancel"} <= set(response.json()["paths"])

def test_docs_page_is_public(client, db):
    assert client.get("/api/docs").status_code == 200
```

- [ ] **Step 2: Run and see them fail**

Run: `pytest tests/test_schema.py -v`
Expected: FAIL with 404.

- [ ] **Step 3: Implement**

Install the pinned package, add `drf_spectacular` to `INSTALLED_APPS`, set `DEFAULT_SCHEMA_CLASS`, add `SpectacularAPIView` and `SpectacularSwaggerView` with `AllowAny`. Add `extend_schema` where request and response serializers differ (register, event create, edit, cancel).

- [ ] **Step 4: Validate and test**

Run: `python manage.py spectacular --validate --fail-on-warn --file "$env:TEMP\seatlock-schema.yml"; pytest -v; ruff check .; python manage.py makemigrations --check --dry-run`
Expected: no schema warnings, all tests pass, "No changes detected".

- [ ] **Step 5: Update CI and README**

CI gets a step `python manage.py spectacular --validate --fail-on-warn --file /tmp/schema.yml`. The README status line, API table and roadmap say what now works, and point to `/api/docs`.

- [ ] **Step 6: Commit**

```powershell
git add requirements.txt config accounts events tests/test_schema.py .github README.md; git commit -m "docs: add OpenAPI schema and Swagger UI"
```

- [ ] **Step 7: Publish (needs the developer's go-ahead)**

Ask before merging into `main` and pushing. Done when the CI run is green.
