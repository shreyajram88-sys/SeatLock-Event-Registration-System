# Phase 5: Hardening Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make SeatLock safe to put on the internet, and publish measured performance numbers.

**Architecture:** One error shape from a DRF exception handler; request-id logging in middleware; DRF throttles backed by Redis that fail open; gunicorn in Docker with a bounded thread count; Locust for load; a single free Render web service running API and worker together, with Neon PostgreSQL.

**Tech Stack:** existing stack plus gunicorn 27.0.1, whitenoise 6.12.0, locust 2.48.0 (dev only). No new logging library.

**Spec:** `docs/superpowers/specs/2026-12-24-seatlock-design.md`

## Global Constraints

- Django 5.2 LTS, PostgreSQL 17, Python 3.13. Tests never require Redis or a network.
- No paid service. Every resume number is backed by a script and a results file in the repo.
- Seat availability is never decided from a cache. Lock order stays: idempotency key, event, registrations.
- Never log passwords, tokens, email addresses or request bodies.
- No Claude co-author or footer lines on commits or PRs.
- Branch `phase-5-hardening`. Do not push, merge or deploy without the user's go-ahead.
- Edit files with the file tools; long inline scripts have been blocked by the permission check.

## Review Focus

1. Redis down or frozen: requests still succeed quickly, without rate limiting.
2. A forged `X-Forwarded-For` header must not buy a fresh rate limit.
3. 1,000 people registering at once: no 5xx, no overselling; requests queue.
4. A crash (500) returns the standard JSON shape and leaks no stack trace with `DEBUG=0`.
5. A fresh clone on Windows: shell scripts must still run inside Linux containers.

## Decisions made in this plan

- **One error shape:** `{"detail": str, "code": str}`, plus `"errors": {field: [messages]}` for validation failures. This changes today's validation responses.
- **Limits** (env-overridable): login 10/min per IP, sign-up 5/min per IP, refresh 30/min per IP, anonymous reads 120/min, logged-in requests 300/min.
- **Hosting:** Render free web service and free Key Value, Neon free PostgreSQL (Render's free database is deleted 30 days after creation). Render free sleeps after 15 idle minutes and takes about a minute to wake; queued email waits until then. Free services also block the usual mail ports, so the live demo only logs emails.
- **Benchmarks run locally in Docker**, not on the free host, with rate limiting off and the machine described.
- **Included from earlier reviews:** small deferred fixes (Task 1), and an email when an event's date or location changes.

---

### Task 1: Error shape and deferred fixes

**Files:** Create `config/errors.py`, `tests/test_errors.py`. Modify `config/settings.py`, `config/urls.py`, `accounts/`, `events/`, `notifications/`.

**Produces:** `exception_handler(exc, context) -> Response | None`; `handler404`, `handler500` JSON views.

- [ ] Tests first:
  - `test_validation_error_shape`: bad register body → 400, `code == "invalid"`, `"email" in body["errors"]`.
  - `test_auth_and_not_found_shape`: no token → 401 `not_authenticated`; `/api/events/999999` → 404 `not_found`; `/api/nope` → 404 JSON `not_found`.
  - `test_existing_codes_unchanged`: `already_registered`, `event_closed`, `idempotency_key_reused`.
  - `test_crash_is_json_without_detail`: a view patched to raise → 500 `{"code": "server_error"}`, exception text absent.
  - `test_refresh_for_deleted_user_is_401`.
  - `test_email_over_254_after_lowercasing_is_400`; `test_non_object_body_is_400`.
  - `test_description_over_5000_is_400`.
  - `test_date_or_location_change_emails_active_registrants` (kind `event_updated`; a title-only edit queues nothing).
  - `test_nul_in_send_error_is_recorded`; `test_failed_send_is_logged` (warning, error on the 5th attempt).
  - `test_drain_continues_past_100`: 150 queued messages are all sent by one task run.
- [ ] Run them; expect failures for the missing behaviour.
- [ ] Implement. `send_pending_emails` loops `send_pending()` until it returns 0 or 60 s pass. Update the OpenAPI `ErrorSerializer` and older tests that read field errors at the top level.
- [ ] `ruff check .`, `pytest -q`, schema validation all pass. Commit `feat: return one error shape and close deferred gaps`.

### Task 2: Structured logs and health checks

**Files:** Create `config/logging.py`, `config/middleware.py`, `config/health.py`, `tests/test_logging.py`.

**Produces:** `RequestIdMiddleware` (sets `X-Request-ID`); `JsonFormatter`; `GET /healthz` (no database), `GET /readyz` (database; 503 if down).

- [ ] Tests first:
  - `test_response_has_request_id`; an incoming id is kept only if it matches `^[A-Za-z0-9-]{1,64}$`.
  - `test_one_log_line_per_request` with `method`, `path`, `status`, `duration_ms`, `user_id`, `request_id`.
  - `test_log_line_has_no_secrets`: after login, neither password, token nor email appears.
  - `test_healthz_uses_no_queries`; `test_readyz_503_when_database_fails`.
- [ ] Implement with stdlib `logging`, one JSON object per line. Log unhandled errors with traceback and request id. Set `CELERY_WORKER_HIJACK_ROOT_LOGGER = False`.
- [ ] Checks pass. Commit `feat: add request logging and health checks`.

### Task 3: Rate limiting

**Files:** Create `config/throttles.py`, `tests/test_throttling.py`. Modify settings, auth views, `tests/conftest.py`, `.env.example`, compose.

**Produces:** `FailOpenScopedThrottle`, `FailOpenAnonThrottle`, `FailOpenUserThrottle`. Settings `CACHE_URL` (unset → in-memory), `NUM_PROXIES` (default 0), `RATE_LIMITS_ENABLED` (default true).

- [ ] Look up Django 5.2 `RedisCache` options and DRF 3.18 throttling docs first.
- [ ] Tests first:
  - `test_eleventh_login_in_a_minute_is_429` with `code == "throttled"` and `Retry-After`.
  - `test_forged_forwarded_for_shares_the_limit`.
  - `test_broken_cache_allows_the_request`: cache `get` raises → 200, one warning.
  - `test_redis_cache_has_timeouts`: connect and read timeouts ≤ 1 s.
  - `test_health_checks_are_not_throttled`.
- [ ] Implement. `conftest` clears the cache around each test.
- [ ] Manual: `docker compose pause redis`, register for an event, expect 201; unpause.
- [ ] Checks pass. Commit `feat: rate limit the API`.

### Task 4: Production server and load test

**Files:** Create `loadtest/locustfile.py`, `events/management/commands/seed_loadtest.py`, `loadtest/burst.py`, `gunicorn.conf.py`, `docs/performance.md`, `.gitattributes`. Modify `Dockerfile`, compose, requirements.

**Produces:** `seed_loadtest --users N --events M` writing access tokens to a gitignored file; `burst.py --users N` printing status counts, p50/p95/p99 and the confirmed count.

- [ ] Write the load scripts, then **measure the current `runserver` first** (baseline): browse for 60 s at 50 users; bursts of 100, 500 and 1,000 registrations for 100 seats. Record results, errors included.
- [ ] Serve with gunicorn: `gthread`, 2 workers × 8 threads, timeout 30 s; `CONN_MAX_AGE=60`, `CONN_HEALTH_CHECKS=True`. Give `api` a healthcheck and make `worker` wait for it. Compose honours `POSTGRES_PORT`. `.gitattributes`: `*.sh text eol=lf`.
- [ ] Rerun the same load. Required: zero 5xx at 1,000, exactly 100 confirmed, 900 waitlisted. If not met, use superpowers:systematic-debugging; do not lower the bar silently.
- [ ] `docs/performance.md`: before and after tables, hardware, commands.
- [ ] Commit `feat: serve with gunicorn and publish load test results`.

### Task 5: Query analysis

**Files:** Modify `docs/performance.md`; add migrations only where a plan justifies them.

- [ ] Seed 10,000 events and 100,000 registrations.
- [ ] `EXPLAIN (ANALYZE, BUFFERS)` for: event list, event search, my registrations, next on the waitlist, next outbox message (including the older-unsent check).
- [ ] Add an index only where a sequential scan or sort dominates (candidates: `pg_trgm` GIN for search; partial index on unsent outbox rows by recipient). Record before and after; say so where no index was needed.
- [ ] Tests and migration check pass. Commit `perf: record query plans and add justified indexes`.

### Task 6: Deployment files and README

**Files:** Create `render.yaml`, `scripts/start-free.sh`, `docs/deployment.md`. Modify settings, urls, requirements, README, CI.

**Produces:** settings `POSTGRES_SSLMODE` (default `prefer`); production security settings when `DEBUG` is off and `HTTPS_ONLY=1`.

- [ ] Look up current Render Blueprint and Neon connection docs first.
- [ ] Test first: `test_healthz_is_not_redirected_to_https`.
- [ ] Add whitenoise, `collectstatic` in the image, HTTPS redirect, HSTS, secure cookies, proxy header, CSRF trusted origin. `manage.py check --deploy` is clean or each remaining warning is explained; run it in CI.
- [ ] `start-free.sh`: migrate; run Celery (`--concurrency=1 -B`) in a restart loop in the background; `exec gunicorn` with 1 worker to fit 512 MB.
- [ ] Verify the script in a local container with `--memory=512m`.
- [ ] `docs/deployment.md`: account creation (the user's own steps), environment variables, running `make_organizer` from the laptop against Neon (free Render has no shell), and checking `NUM_PROXIES` against the real proxy chain.
- [ ] README: features, limits, performance summary, roadmap status. Commit `feat: add free-tier deployment`.

## Going live (after review and merge)

Needs the user: create the Neon and Render accounts and enter the secrets. Check at sign-up whether Render asks for a card; its free-tier page does not say. Then verify `/healthz`, `/api/docs`, a full register flow, a 429, and a forged-header request. The live demo is not used for benchmarks.
