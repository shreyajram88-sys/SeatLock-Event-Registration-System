# SeatLock

An event registration backend built with Django REST Framework and PostgreSQL. Its goal is to never oversell a seat, even when many people register at once.

**Status:** phases 1 to 6 of the roadmap below. You can create accounts, browse and search events (by words or by meaning), register, cancel and join a waitlist, and manage your own events as an organizer. Changes are emailed in the background. A live copy runs at https://seatlock-cdgz.onrender.com/api/docs on free hosting. It searches by words only, because the model doesn't fit in its memory, and the first request after 15 idle minutes takes about a minute.

In a [search test](docs/search-evaluation.md) on 100 made-up events and 50 queries, meaning-based search (`mode=semantic`) found 95% of the right events in the first five results, the default `hybrid` mode 86%, and plain text matching 32%.

In [local load tests](docs/performance.md), 1,000 people registering at once for 100 seats got exactly 100 confirmed, 900 waitlisted and no errors.

## Live demo

**Try it: https://seatlock-cdgz.onrender.com/api/docs** (free hosting: the first visit after 15 idle minutes takes about a minute, and search there matches words only).

[![Watch the 54-second demo video](docs/demo/video-cover.png)](docs/demo/seatlock-demo.mp4)

[Watch the demo video](docs/demo/seatlock-demo.mp4) (54 seconds, captioned). The narration is an AI voice: [Piper](https://github.com/OHF-Voice/piper1-gpl) with the `en_US-libritts_r-medium` voice (CC BY 4.0). Except for the live documentation page, it shows a local copy with demo data.

| Live API documentation | Search by meaning (local) | A full event (local) |
|---|---|---|
| ![API documentation](docs/demo/01-live-api-docs.png) | ![Searching "learn to code" finds a Python bootcamp](docs/demo/02-search-by-meaning.png) | ![An event with no seats left](docs/demo/03-full-event.png) |

## Setup (Windows PowerShell)

You need Python 3.13 and Docker Desktop.

```powershell
python -m venv "$HOME\.venvs\seatlock"
& "$HOME\.venvs\seatlock\Scripts\Activate.ps1"
pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

Edit `.env` and replace the two placeholder values. Then:

To run everything (API, database, Redis and the email worker) in Docker:

```powershell
docker compose up -d --build --wait
```

Emails are printed in the worker's log:

```powershell
docker compose logs -f worker
```

To work on the code, run only the database and Redis in Docker and the server on your machine:

```powershell
docker compose up -d --wait db redis
python manage.py migrate
python manage.py runserver
```

In this mode emails wait in the database until you start a worker with `docker compose up -d worker`.

## API

| Endpoint | Body | Returns |
|---|---|---|
| `POST /api/auth/register` | `name`, `email`, `password` | the new user |
| `POST /api/auth/login` | `email`, `password` | `access` and `refresh` tokens |
| `POST /api/auth/refresh` | `refresh` | a new `access` token |
| `GET /api/auth/me` | none; send `Authorization: Bearer <access>` | the current user |
| `GET /api/events` | `search`, `page`, `page_size` as query parameters | upcoming events (`search` up to 100 characters) |
| `GET /api/events/search` | `q` (up to 200 characters) and `mode` (`hybrid`, `keyword`, `semantic`) | the 20 best upcoming events, and the `mode` used |
| `GET /api/events/{id}` | none | one event with its remaining seats |
| `POST /api/events` | event fields (organizers) | the new event |
| `PATCH /api/events/{id}` | any event fields (owner) | the updated event |
| `POST /api/events/{id}/cancel` | none (owner) | the cancelled event |
| `POST /api/events/{id}/register` | none (logged in) | your new registration |
| `GET /api/registrations/me` | `page`, `page_size` as query parameters | your registrations, newest first, 20 per page (at most 100) |
| `POST /api/registrations/{id}/cancel` | none (owner) | the cancelled registration |

If the event is full, registering still returns 201, with the status `waitlisted`. When a seat frees up, or the organizer raises the capacity, whoever has waited longest is confirmed in the same transaction. Registering returns 409 with a `code` of `already_registered` or `event_closed`. To retry safely, send an `Idempotency-Key` header (any unique string up to 255 characters): a repeat with the same key returns the first successful response, marked `Idempotent-Replayed: true`, instead of acting again. A replay shows that original response, not the current state: if you have cancelled since, it still says `confirmed`, so use a new key for each new attempt. Reusing a key for a different request returns 422 with the code `idempotency_key_reused`.

Cancelling an event also cancels everyone's registration for it. Registrations can't be cancelled after the event starts.

Event fields are `title`, `description` (optional), `date_time`, `location` and `capacity`. `date_time` must include a UTC offset, such as `2030-05-01T18:00:00+05:30`.

With the server running, try the API at http://localhost:8000/api/docs.

### Errors

Every error is JSON with a `detail` message and a `code`. Invalid input has the code `invalid` and lists the problems by field:

```json
{"detail": "Invalid input.", "code": "invalid", "errors": {"email": ["Enter a valid email address."]}}
```

### Rate limits

| Requests | Limit per minute |
|---|---|
| Log in, per address | 10 |
| Sign up, per address | 5 |
| Refresh a token, per address | 30 |
| Search (`/api/events/search`), per address | 30 |
| Anonymous requests, per address | 120 |
| Logged-in requests, per user | 300 |

Over the limit returns 429 with the code `throttled` and a `Retry-After` header. Counts are kept in Redis; if Redis is down, requests are let through unlimited.

### Logs and health

Each request writes one JSON log line with its method, path, status, duration, user id and request id. The id is returned in `X-Request-ID`. `GET /healthz` says the process is up, and `GET /readyz` that the database is reachable.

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

| 50 users, 5 seats | Confirmed seats |
|---|---|
| With the row lock | 5 (the other 45 are waitlisted) |
| With the lock removed | 50 |

Some other stress tests can still pass with the lock removed, because unique indexes or other checks also protect those cases.

## How search works

`GET /api/events/search` ranks upcoming events two ways: PostgreSQL full-text search for words, and vector similarity (`pgvector`) for meaning. `hybrid`, the default, merges the two with Reciprocal Rank Fusion. The model, `BAAI/bge-small-en-v1.5`, runs locally through `fastembed`, so there is no paid API.

The worker embeds new and edited events; until then they are found by words only. If the model can't be used, search falls back to words and the response says `"mode": "keyword"`. Set `SEMANTIC_SEARCH=0` to turn the model off.

In the [evaluation](docs/search-evaluation.md), `semantic` scored higher than `hybrid`.

The Docker build downloads the model. Running outside Docker, fetch it and embed existing events once with `python manage.py embed_events`.

## How emails are sent

Each change saves its email to an outbox table in the same transaction, so a crash can't record the change and lose the email. A Celery worker sends the queued rows, started right after the change is saved and again every 30 seconds. If Redis is down, registration still works and the email goes out later.

A failed email is retried after 2, 4, 8 and 16 minutes and abandoned after 5 attempts, with its error kept in the table. Delivery is **at-least-once**: if the worker stops between sending and recording, an email can be sent twice.

One person's emails go out in order: while an earlier one is waiting for a retry, later ones wait behind it.

To send real mail, set `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend` in `.env`, with `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` and `EMAIL_USE_TLS`. This has not been tried against a real mail provider.

Run a single worker with `-B`, or the 30-second sweep is scheduled more than once.

## What the database enforces already

- Emails are unique, ignoring letter case.
- An event's confirmed count can't exceed its capacity.
- A user can't hold two active registrations for one event.

## Performance and deployment

- [Load test results and query plans](docs/performance.md)
- [Search evaluation](docs/search-evaluation.md)
- [Deploying for free with Render and Neon](docs/deployment.md)

While Redis is down, registering still works and the email is sent later, but requests are slower. In local tests a registration took 3 seconds with Redis frozen and 8 seconds with its container stopped, mostly Docker being slow to give up on looking up its name.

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
