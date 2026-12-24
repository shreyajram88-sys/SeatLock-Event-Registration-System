# SeatLock

An event registration backend built with Django REST Framework and PostgreSQL. Its goal is to never oversell a seat, even when many people register at once.

**Status:** phases 1 to 3 of the roadmap below. You can create accounts, browse and search events, register and cancel, and manage your own events as an organizer. The waitlist and emails are not built yet.

## Setup (Windows PowerShell)

You need Python 3.13 and Docker Desktop.

```powershell
python -m venv "$HOME\.venvs\seatlock"
& "$HOME\.venvs\seatlock\Scripts\Activate.ps1"
pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

Edit `.env` and replace the two placeholder values. Then:

```powershell
docker compose up -d --wait
python manage.py migrate
python manage.py runserver
```

## API

| Endpoint | Body | Returns |
|---|---|---|
| `POST /api/auth/register` | `name`, `email`, `password` | the new user |
| `POST /api/auth/login` | `email`, `password` | `access` and `refresh` tokens |
| `POST /api/auth/refresh` | `refresh` | a new `access` token |
| `GET /api/auth/me` | none; send `Authorization: Bearer <access>` | the current user |
| `GET /api/events` | `search`, `page`, `page_size` as query parameters | upcoming events (`search` up to 100 characters) |
| `GET /api/events/{id}` | none | one event with its remaining seats |
| `POST /api/events` | event fields (organizers) | the new event |
| `PATCH /api/events/{id}` | any event fields (owner) | the updated event |
| `POST /api/events/{id}/cancel` | none (owner) | the cancelled event |
| `POST /api/events/{id}/register` | none (logged in) | your new registration |
| `GET /api/registrations/me` | `page`, `page_size` as query parameters | your registrations, newest first, 20 per page (at most 100) |
| `POST /api/registrations/{id}/cancel` | none (owner) | the cancelled registration |

Registering returns 409 with a `code` of `event_full`, `already_registered` or `event_closed`. To retry safely, send an `Idempotency-Key` header (any unique string up to 255 characters): a repeat with the same key returns the first successful response, marked `Idempotent-Replayed: true`, instead of acting again. A replay shows that original response, not the current state: if you have cancelled since, it still says `confirmed`, so use a new key for each new attempt. Reusing a key for a different request returns 422 with the code `idempotency_key_reused`.

Cancelling an event also cancels everyone's registration for it. Registrations can't be cancelled after the event starts.

Event fields are `title`, `description` (optional), `date_time`, `location` and `capacity`. `date_time` must include a UTC offset, such as `2030-05-01T18:00:00+05:30`.

With the server running, try the API at http://localhost:8000/api/docs.

Everyone who signs up is an attendee. To make someone an organizer:

```powershell
python manage.py make_organizer person@example.com
```

## Tests

```powershell
pytest
ruff check .
```

Tests run against PostgreSQL, because SQLite ignores row locks.

## How overselling is prevented

1. **Row lock.** Registering, cancelling and editing capacity all run in a transaction that first locks the event row with `SELECT ... FOR UPDATE`. Requests for the same event take turns; other events are unaffected.
2. **One lock order.** Idempotency key, then event, then registrations, so these operations don't deadlock each other.
3. **Database backstops.** A check constraint keeps the confirmed count within capacity, and a partial unique index allows one active registration per user and event.

The stress tests in `tests/test_concurrency.py` send simultaneous requests, each on its own database connection:

| 50 users, 5 seats | Successful registrations |
|---|---|
| With the row lock | 5 (the other 45 get 409) |
| With the lock removed | 50 |

With the lock removed, the 50-user race fails, and so do the tests that race registration against a cancellation, a capacity cut and an event cancellation. Some other tests can still pass, because unique indexes or other checks also protect those cases.

## What the database enforces already

- Emails are unique, ignoring letter case.
- An event's confirmed count can't exceed its capacity.
- A user can't hold two active registrations for one event.

## Roadmap

| Phase | Scope |
|---|---|
| 1 | Project, accounts, JWT auth, data models, CI |
| 2 | Event endpoints: create, update, cancel, list, search |
| 3 | Registration with row locking, idempotency, concurrency tests |
| 4 | Waitlist, background email |
| 5 | Rate limiting, logging, load test, deployment |
| 6 | Hybrid semantic event search |
| 7 | QR code tickets (optional) |

The full design is in [docs/superpowers/specs](docs/superpowers/specs/2026-12-24-seatlock-design.md).
