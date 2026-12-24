# SeatLock Phase 1 (Foundation) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A tested Django API on PostgreSQL with JWT auth, the three core models guarded by database constraints, and CI.

**Architecture:** One Django project (`config`) with three apps: `accounts`, `events`, `registrations`. Invariants live in model `Meta.constraints`, so later phases can rely on the database. Settings come from environment variables.

**Tech Stack:** Python 3.13, Django 5.2 LTS, DRF, SimpleJWT, psycopg 3, PostgreSQL 17 (Docker Compose), pytest, ruff, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-24-seatlock-design.md`

## Global Constraints

- `requirements.txt`: `Django==5.2.20`, `djangorestframework==3.18.3`, `djangorestframework-simplejwt==5.5.1`, `psycopg[binary]==3.3.11`, `python-dotenv>=1,<2`
- `requirements-dev.txt`: `-r requirements.txt`, `pytest==9.2.0`, `pytest-django==4.14.0`, `ruff==0.17.8`
- PostgreSQL only, never SQLite.
- `TIME_ZONE = "UTC"`, `USE_TZ = True`.
- No secrets in git. `.env` is ignored; `.env.example` is committed with placeholders.
- The virtual environment lives outside the project, at `$HOME\.venvs\seatlock`, because the project folder syncs to OneDrive.
- `AUTH_USER_MODEL = "accounts.User"` must exist before the first `manage.py migrate`.
- Commit messages end with `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`.

## Prerequisite (the developer does this once)

Docker is not installed on this machine. Install Docker Desktop, accept its terms, restart if asked, and start it:

```powershell
winget install -e --id Docker.DockerDesktop
```

Done when `docker compose version` and `docker info` both succeed.

## Review Focus

1. Same email with different case or surrounding spaces: 400 on register, and login still works (Task 3).
2. Two simultaneous registrations with one email: the loser gets 400, not 500 (Task 3).
3. `role` or `is_staff` sent to register: ignored (Task 3).
4. Missing, null or non-object request body: 400, not 500 (Task 3).
5. A valid token belonging to a deactivated user: 401 (Task 3).

---

### Task 1: Project scaffold and database

**Files:**
- Create: `.gitignore`, `.env.example`, `.env` (not committed), `requirements.txt`, `requirements-dev.txt`, `docker-compose.yml`, `manage.py`, `config/{__init__,settings,urls,wsgi,asgi}.py`, `pyproject.toml`
- Test: `tests/__init__.py`, `tests/test_database.py`

**Interfaces:**
- Produces: env vars `DJANGO_SECRET_KEY` (required, 32+ characters), `DJANGO_DEBUG` (default `0`), `DJANGO_ALLOWED_HOSTS` (default `localhost,127.0.0.1`), `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST` (default `localhost`), `POSTGRES_PORT` (default `5432`).

- [ ] **Step 1: Initialise git and ignore rules**

Run `git init -b main`. `.gitignore` covers `.env`, `__pycache__/`, `.pytest_cache/`, `.ruff_cache/`, `.venv/`.

- [ ] **Step 2: Create the environment**

Write both requirements files from Global Constraints, then:

```powershell
python -m venv "$HOME\.venvs\seatlock"; & "$HOME\.venvs\seatlock\Scripts\Activate.ps1"; pip install -r requirements-dev.txt
```

Expected: installs without resolver errors.

- [ ] **Step 3: Add the database service**

`docker-compose.yml` has one service, `db`: image `postgres:17`, the three `POSTGRES_*` values from `.env`, port `127.0.0.1:5432:5432`, a named volume, and a `pg_isready` healthcheck. `.env.example` lists every variable above with placeholder values; copy it to `.env` and fill in generated values.

Run: `docker compose up -d --wait`
Expected: `db` is healthy.

- [ ] **Step 4: Write the failing test**

```python
import pytest
from django.db import connection

@pytest.mark.django_db
def test_uses_postgresql():
    assert connection.vendor == "postgresql"
```

In `pyproject.toml` set `DJANGO_SETTINGS_MODULE = "config.settings"` for pytest, `testpaths = ["tests"]`, `pythonpath = ["."]`.

- [ ] **Step 5: Run it and see it fail**

Run: `pytest -v`
Expected: FAIL, `config.settings` cannot be imported.

- [ ] **Step 6: Create the Django project**

Run `django-admin startproject config .`, then edit `config/settings.py`: `load_dotenv(BASE_DIR / ".env")`, env vars as listed, `django.db.backends.postgresql`, add `rest_framework`. Do **not** run `manage.py migrate` yet.

- [ ] **Step 7: Run the test**

Run: `pytest -v`
Expected: 1 passed.

- [ ] **Step 8: Commit**

```powershell
git add .gitignore .env.example requirements.txt requirements-dev.txt docker-compose.yml manage.py config pyproject.toml tests docs; git commit -m "chore: scaffold Django project on PostgreSQL" -m "Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>"
```

---

### Task 2: Custom user model and organizer command

**Files:**
- Create: `accounts/` app (`models.py`, `apps.py`, `migrations/`, `management/commands/make_organizer.py`)
- Modify: `config/settings.py` (`INSTALLED_APPS`, `AUTH_USER_MODEL`)
- Test: `tests/test_user_model.py`

**Interfaces:**
- Produces: `accounts.models.User(AbstractBaseUser, PermissionsMixin)` with `name`, `email`, `role`, `is_active`, `is_staff`, `created_at`; `User.Role.ATTENDEE = "attendee"`, `User.Role.ORGANIZER = "organizer"`; `User.objects.create_user(email: str, name: str, password: str, **extra) -> User`; `create_superuser` with the same parameters; command `manage.py make_organizer <email>`.

- [ ] **Step 1: Write the failing tests**

```python
import pytest
from django.core.management import call_command, CommandError
from django.db import IntegrityError, transaction
from accounts.models import User

pytestmark = pytest.mark.django_db

def make(email="asha@example.com", **extra):
    return User.objects.create_user(email=email, name="Asha", password="s3cure-pass-91", **extra)

def test_defaults_to_attendee_and_hashes_password():
    user = make()
    assert user.role == "attendee"
    assert user.password != "s3cure-pass-91" and user.check_password("s3cure-pass-91")

def test_email_is_trimmed_and_lowercased():
    assert make("  Asha@Example.COM ").email == "asha@example.com"

def test_database_rejects_same_email_in_other_case():
    make()
    other = make("other@example.com")
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.filter(pk=other.pk).update(email="ASHA@example.com")

def test_database_rejects_unknown_role():
    user = make()
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.filter(pk=user.pk).update(role="admin")

def test_make_organizer_promotes_user():
    user = make()
    call_command("make_organizer", "ASHA@example.com")
    user.refresh_from_db()
    assert user.role == "organizer"

def test_make_organizer_unknown_email_fails():
    with pytest.raises(CommandError):
        call_command("make_organizer", "nobody@example.com")
```

- [ ] **Step 2: Run and see them fail**

Run: `pytest tests/test_user_model.py -v`
Expected: FAIL, no module `accounts`.

- [ ] **Step 3: Implement the model, manager and command**

`USERNAME_FIELD = "email"`, `REQUIRED_FIELDS = ["name"]`. Normalise with `email.strip().lower()` in the manager and in `get_by_natural_key`. Constraints: `UniqueConstraint(Lower("email"), name="user_email_ci_unique")` and `CheckConstraint(condition=Q(role__in=[...]), name="user_role_valid")`; `email` also has `unique=True`, which Django requires for `USERNAME_FIELD`. `create_superuser` sets `is_staff` and `is_superuser`.

- [ ] **Step 4: Make the migration and run the tests**

Run: `python manage.py makemigrations accounts; pytest -v`
Expected: all pass.

- [ ] **Step 5: Apply to the development database**

Run: `python manage.py migrate`
Expected: `accounts.0001_initial... OK`.

- [ ] **Step 6: Commit**

```powershell
git add accounts config/settings.py tests/test_user_model.py; git commit -m "feat: add email-based user model with roles" -m "Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>"
```

---

### Task 3: Auth API

**Files:**
- Create: `accounts/serializers.py`, `accounts/views.py`, `accounts/urls.py`
- Modify: `config/settings.py`, `config/urls.py`
- Test: `tests/test_auth_api.py`

**Interfaces:**
- Consumes: `User`, `User.objects.create_user` (Task 2).
- Produces: `POST /api/auth/register` `{name, email, password}` -> 201 `{id, name, email, role}`; `POST /api/auth/login` `{email, password}` -> 200 `{access, refresh}`; `POST /api/auth/refresh` `{refresh}` -> 200 `{access}`; `GET /api/auth/me` -> 200 `{id, name, email, role}`. No trailing slashes. `IsAuthenticated` is the default permission; register, login and refresh allow anyone.

- [ ] **Step 1: Write the failing tests**

```python
from unittest.mock import patch
import pytest
from rest_framework.test import APIClient
from accounts.models import User

pytestmark = pytest.mark.django_db
BODY = {"name": "Asha", "email": "asha@example.com", "password": "s3cure-pass-91"}

@pytest.fixture
def client():
    return APIClient()

def register(client, **over):
    return client.post("/api/auth/register", {**BODY, **over}, format="json")

def login(client, email=BODY["email"], password=BODY["password"]):
    return client.post("/api/auth/login", {"email": email, "password": password}, format="json")

def test_register_returns_user_without_password(client):
    r = register(client)
    assert r.status_code == 201
    assert set(r.json()) == {"id", "name", "email", "role"}

def test_register_ignores_privileged_fields(client):
    register(client, role="organizer", is_staff=True, is_superuser=True)
    u = User.objects.get()
    assert (u.role, u.is_staff, u.is_superuser) == ("attendee", False, False)

def test_duplicate_email_any_case_is_400(client):
    register(client)
    r = register(client, email=" ASHA@Example.com ")
    assert r.status_code == 400 and "email" in r.json()

def test_duplicate_that_slips_past_validation_is_400(client):
    register(client)
    # Simulate the race: the pre-check sees no existing user.
    with patch("accounts.serializers.email_taken", return_value=False):
        r = register(client)
    assert r.status_code == 400 and "email" in r.json()

@pytest.mark.parametrize("body", [{}, {"email": None, "name": None, "password": None}, []])
def test_malformed_body_is_400(client, body):
    assert client.post("/api/auth/register", body, format="json").status_code == 400

def test_weak_password_is_400(client):
    assert register(client, password="123").status_code == 400

def test_login_ignores_email_case(client):
    register(client)
    r = login(client, email="ASHA@EXAMPLE.COM")
    assert r.status_code == 200 and {"access", "refresh"} <= set(r.json())

def test_wrong_password_is_401(client):
    register(client)
    assert login(client, password="nope-nope-nope").status_code == 401

def test_me_requires_token(client):
    assert client.get("/api/auth/me").status_code == 401

def test_me_and_refresh(client):
    register(client)
    tokens = login(client).json()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
    assert client.get("/api/auth/me").json()["email"] == BODY["email"]
    r = client.post("/api/auth/refresh", {"refresh": tokens["refresh"]}, format="json")
    assert r.status_code == 200 and "access" in r.json()

def test_deactivated_user_token_is_401(client):
    register(client)
    access = login(client).json()["access"]
    User.objects.update(is_active=False)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    assert client.get("/api/auth/me").status_code == 401
```

- [ ] **Step 2: Run and see them fail**

Run: `pytest tests/test_auth_api.py -v`
Expected: FAIL (404s, or missing `accounts.serializers`).

- [ ] **Step 3: Implement serializers, views and URLs**

In `accounts/serializers.py`: `email_taken(email: str) -> bool`, `RegisterSerializer`, `UserSerializer`. Declare `email` as a plain `EmailField` so the automatic unique validator does not bypass `email_taken`. Validate passwords with Django's `validate_password`. In `create`, wrap the insert in `transaction.atomic()` and turn `IntegrityError` into a `ValidationError` on `email`. Login and refresh use SimpleJWT's `TokenObtainPairView` and `TokenRefreshView`. Settings: `JWTAuthentication`, `IsAuthenticated`, access token 15 minutes, refresh 1 day, the four standard password validators.

- [ ] **Step 4: Run all tests**

Run: `pytest -v`
Expected: all pass.

- [ ] **Step 5: Commit**

```powershell
git add accounts config tests/test_auth_api.py; git commit -m "feat: add JWT registration, login, refresh and profile endpoints" -m "Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>"
```

---

### Task 4: Event and Registration models

**Files:**
- Create: `events/` and `registrations/` apps (`models.py`, `apps.py`, `migrations/`)
- Modify: `config/settings.py` (`INSTALLED_APPS`)
- Test: `tests/test_constraints.py`

**Interfaces:**
- Consumes: `User` (Task 2).
- Produces: `events.models.Event` with `title`, `description`, `date_time`, `location`, `capacity`, `confirmed_count` (default 0), `organizer` (FK, `PROTECT`, `related_name="events"`), `status` (`Event.Status.ACTIVE | CANCELLED`), `created_at`, `updated_at`. `registrations.models.Registration` with `user` and `event` (FKs, `PROTECT`, `related_name="registrations"`), `status` (`Registration.Status.CONFIRMED | WAITLISTED | CANCELLED`, default `CONFIRMED`), `registered_at`, `updated_at`.

- [ ] **Step 1: Write the failing tests**

```python
from datetime import timedelta
import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone
from accounts.models import User
from events.models import Event
from registrations.models import Registration

pytestmark = pytest.mark.django_db

@pytest.fixture
def user():
    return User.objects.create_user(email="a@example.com", name="A", password="s3cure-pass-91")

@pytest.fixture
def event(user):
    return Event.objects.create(title="Meetup", description="", location="Hall", capacity=2,
                                date_time=timezone.now() + timedelta(days=1), organizer=user)

def rejected(fn):
    with pytest.raises(IntegrityError), transaction.atomic():
        fn()

@pytest.mark.parametrize("changes", [
    {"capacity": 0}, {"confirmed_count": 3}, {"confirmed_count": -1}, {"status": "draft"}])
def test_event_constraints(event, changes):
    rejected(lambda: Event.objects.filter(pk=event.pk).update(**changes))

@pytest.mark.parametrize("first", ["confirmed", "waitlisted"])
@pytest.mark.parametrize("second", ["confirmed", "waitlisted"])
def test_one_active_registration_per_user_and_event(user, event, first, second):
    Registration.objects.create(user=user, event=event, status=first)
    rejected(lambda: Registration.objects.create(user=user, event=event, status=second))

def test_can_register_again_after_cancelling(user, event):
    Registration.objects.create(user=user, event=event, status="cancelled")
    Registration.objects.create(user=user, event=event, status="cancelled")
    Registration.objects.create(user=user, event=event)
    assert Registration.objects.count() == 3

def test_unknown_registration_status_rejected(user, event):
    rejected(lambda: Registration.objects.create(user=user, event=event, status="maybe"))
```

- [ ] **Step 2: Run and see them fail**

Run: `pytest tests/test_constraints.py -v`
Expected: FAIL, no module `events`.

- [ ] **Step 3: Implement both models**

Constraint names: `event_capacity_positive`, `event_confirmed_within_capacity` (`confirmed_count__lte=F("capacity")`; `PositiveIntegerField` already blocks negatives), `event_status_valid`, `registration_one_active_per_user_event` (conditional `UniqueConstraint` on `user, event`), `registration_status_valid`. Indexes: `event_date_idx` (`date_time`, `id`), `reg_event_queue_idx` (`event`, `status`, `registered_at`), `reg_user_status_idx` (`user`, `status`).

- [ ] **Step 4: Migrate and run all tests**

Run: `python manage.py makemigrations events registrations; python manage.py migrate; pytest -v`
Expected: migrations apply; all pass.

- [ ] **Step 5: Commit**

```powershell
git add events registrations config/settings.py tests/test_constraints.py; git commit -m "feat: add event and registration models with database constraints" -m "Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>"
```

---

### Task 5: CI and README

**Files:**
- Create: `.github/workflows/ci.yml`, `README.md`

**Interfaces:**
- Consumes: env var names from Task 1.

- [ ] **Step 1: Write the workflow**

Runs on push and pull request, `ubuntu-latest`, `actions/checkout@v7`, `actions/setup-python@v7` with Python 3.13, a `postgres:17` service with a health check, and throwaway CI-only values for the env vars. Steps: install `requirements-dev.txt`, `ruff check .`, `python manage.py makemigrations --check --dry-run`, `pytest -v`.

- [ ] **Step 2: Write the README**

What SeatLock is, setup commands for PowerShell, the four auth endpoints, how to run tests, and the phase table from the spec. No claims about features that are not built yet.

- [ ] **Step 3: Run the CI steps locally**

Run: `ruff check .; python manage.py makemigrations --check --dry-run; pytest -v`
Expected: no lint errors, "No changes detected", all tests pass.

- [ ] **Step 4: Commit**

```powershell
git add .github README.md; git commit -m "ci: run lint, migration check and tests" -m "Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>"
```

- [ ] **Step 5: Push and confirm CI (needs the developer's go-ahead)**

Ask before creating the GitHub repository or pushing; the developer chooses the name and whether it is public. Done when the workflow run is green.
