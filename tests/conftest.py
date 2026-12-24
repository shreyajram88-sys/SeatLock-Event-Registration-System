from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from events.models import Event


def _user(email, role):
    return User.objects.create_user(
        email=email, name=email.split("@")[0], password="s3cure-pass-91", role=role
    )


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
