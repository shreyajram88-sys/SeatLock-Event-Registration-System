from datetime import timedelta
from unittest.mock import Mock

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from events.models import Event


def _user(email, role):
    return User.objects.create_user(
        email=email, name=email.split("@")[0], password="s3cure-pass-91", role=role
    )


@pytest.fixture(autouse=True)
def kick(monkeypatch):
    """Stand in for queuing the Celery task, so no test needs Redis."""
    from notifications.tasks import send_pending_emails

    mock = Mock()
    monkeypatch.setattr(send_pending_emails, "delay", mock)
    return mock


@pytest.fixture(autouse=True)
def fresh_rate_limits(settings):
    """In-memory limits, emptied per test, whatever .env says."""
    from django.core.cache import cache

    settings.CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
    cache.clear()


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
        fields = dict(
            title="Python Meetup",
            description="Talks",
            location="Chennai",
            capacity=10,
            date_time=timezone.now() + timedelta(days=7),
            organizer=organizer,
        )
        return Event.objects.create(**{**fields, **overrides})

    return make


@pytest.fixture
def as_user():
    def make(user):
        api = APIClient()
        api.force_authenticate(user)
        return api

    return make
