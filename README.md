# SeatLock

An event registration backend built with Django REST Framework and PostgreSQL. Its goal is to never oversell a seat, even when many people register at once.

**Status:** phases 1 and 2 of the roadmap below. You can create accounts, browse and search events, and manage your own events as an organizer. Registering for an event is not built yet.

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
