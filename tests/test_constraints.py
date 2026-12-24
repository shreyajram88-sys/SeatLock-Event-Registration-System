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
    return Event.objects.create(
        title="Meetup",
        description="",
        location="Hall",
        capacity=2,
        date_time=timezone.now() + timedelta(days=1),
        organizer=user,
    )


def rejected(fn):
    with pytest.raises(IntegrityError), transaction.atomic():
        fn()


@pytest.mark.parametrize(
    "changes",
    [{"capacity": 0}, {"confirmed_count": 3}, {"confirmed_count": -1}, {"status": "draft"}],
)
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
