# SeatLock: design

Status: design approved 2026-12-24. Lines marked **(call)** were filled in while writing this up; change any you disagree with.

## Intent

A backend where people browse events, register, and view or cancel registrations. It is a portfolio project by an undergraduate AI & ML student, aimed at internship applications for April 2027. The point is to show engineering depth, mainly that seats are never oversold under concurrent load, and to be explainable line by line in an interview.

## Goals

- Never oversell a seat, and never give one user two active registrations for one event.
- Every resume claim is backed by a test or a benchmark in the repo.
- One clean bridge to AI/ML: hybrid semantic event search with a measured evaluation.

## Non-goals and anti-goals

- No frontend, payments or paid APIs.
- No no-show prediction or bot detection (no real data).
- A failure even if it works: features that can't be explained or measured.

## Constraints

- Django 5.2 LTS, Django REST Framework, SimpleJWT, PostgreSQL 17, Python 3.13.
- PostgreSQL in development, tests and CI. Never SQLite: it ignores `select_for_update()`.
- Developer machine is Windows 11 Home.

## Approaches

| Approach | Trade-off | Verdict |
|---|---|---|
| Django + DRF + PostgreSQL | Explicit locking, constraints in migrations, same language as the AI work | **Chosen** |
| Express + PostgreSQL | Same locking is possible; better signal only for Node roles | Not chosen |
| Either framework + MongoDB | Poor fit for relational, transactional data | Not chosen |

## Data model

**users**: `id`, `name`, `email` (unique ignoring case, stored lowercased), `password` (Django hash), `role` (`attendee` | `organizer`, default `attendee`), `is_active`, `is_staff`, `created_at`.

**events**: `id`, `title`, `description`, `date_time` (stored in UTC), `location`, `capacity` (at least 1), `confirmed_count` (0 to `capacity`), `organizer_id`, `status` (`active` | `cancelled`), `created_at`, `updated_at`. Cancelling an event keeps the row **(call)**.

**registrations**: `id`, `user_id`, `event_id`, `status` (`confirmed` | `waitlisted` | `cancelled`), `registered_at`, `updated_at`. One active (`confirmed` or `waitlisted`) row per user and event. Registering again after cancelling makes a new row, so the waitlist is ordered by `registered_at`, then `id`.

Allowed values and counts are enforced by database constraints, not only by application code. Later phases add `idempotency_keys` and `outbox` tables.

## API

| Endpoint | Who | Phase |
|---|---|---|
| `POST /api/auth/register`, `/login`, `/refresh` | anyone | 1 |
| `GET /api/auth/me` **(call)** | logged in | 1 |
| `GET /api/events`, `GET /api/events/{id}` | anyone **(call)** | 2 |
| `POST /api/events`; `PATCH` and cancel an event | organizer; owner only | 2 |
| `POST /api/events/{id}/register` | logged in | 3 |
| `GET /api/registrations/me` | logged in | 3 |
| `POST /api/registrations/{id}/cancel` | owner only | 3 |

## Rules

- Roles are assigned by the server. Organizers are promoted with a management command **(call)**.
- Register, cancel and capacity edits lock the event row first, then touch registrations, all in one transaction.
- Lowering capacity below `confirmed_count` is rejected.
- Cancelling an event cancels its active registrations in the same transaction.
- Registration for past or cancelled events is rejected **(call)**.
- Cancelling someone else's registration returns 404 **(call)**.
- A full event returns 409 until phase 4, then puts the user on the waitlist **(call)**.
- Waitlist promotion happens inside the cancel transaction. Only email is asynchronous.
- Email goes through a transactional outbox and Celery, delivered at least once.
- Idempotency keys are unique per user and key, with a request hash and stored response.
- Seat availability is never decided from a cache.

## Phases

| Phase | Deliverables | Done when |
|---|---|---|
| 1. Foundation | Compose with PostgreSQL, project, user model, JWT auth, models with constraints and indexes, CI | Auth and constraint tests pass in CI |
| 2. Events | Create, update, cancel, list with pagination and search, detail with remaining seats, OpenAPI | Permission tests pass |
| 3. Registration core | Locking, duplicate protection, idempotency, cancel, concurrency tests | Stress test shows no overselling |
| 4. Waitlist and async | Promotion, outbox, Redis, Celery, emails | Promotion and retry tests pass |
| 5. Hardening | Rate limiting, structured logs, one error format, load test, `EXPLAIN ANALYZE` notes, deployment, README | Benchmark numbers published |
| 6. AI search | `pgvector`, local `sentence-transformers`, hybrid ranking, about 50 labelled queries | Recall@5 or nDCG table in README |
| 7. Optional | Signed QR tickets, single-use check-in | A ticket can't be used twice |

Phases 1 to 3 plus a README are the minimum for the resume. Phase 6 starts after phase 5.

## Left to the builder

Serializer and view structure, file names inside each app, pagination style, log format.
