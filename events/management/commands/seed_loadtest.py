"""Create load-test data and print the event id and one access token per user."""

import json
import uuid
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone
from rest_framework_simplejwt.tokens import AccessToken

from accounts.models import User
from events.models import Event


class Command(BaseCommand):
    help = "Seed users and events for load tests."

    def add_arguments(self, parser):
        parser.add_argument("--users", type=int, default=0)
        parser.add_argument("--events", type=int, default=0)
        parser.add_argument("--capacity", type=int, default=100)

    def handle(self, *args, users, events, capacity, **options):
        run = uuid.uuid4().hex[:8]
        organizer = User.objects.create_user(
            email=f"load-org-{run}@example.com",
            name="Load organizer",
            password=None,
            role=User.Role.ORGANIZER,
        )
        start = timezone.now() + timedelta(days=30)

        def event(title, minutes, seats):
            return Event(
                title=title,
                description="Load test event",
                location="Chennai",
                capacity=seats,
                date_time=start + timedelta(minutes=minutes),
                organizer=organizer,
            )

        Event.objects.bulk_create(
            [event(f"Browse event {run} {i}", i, 100) for i in range(events)], batch_size=1000
        )
        target = event(f"Burst event {run}", 0, capacity)
        target.save()
        # No password: tokens are minted here, so sign-up limits don't matter.
        people = User.objects.bulk_create(
            [User(email=f"load-{run}-{i}@example.com", name="Load") for i in range(users)],
            batch_size=1000,
        )
        tokens = [str(AccessToken.for_user(person)) for person in people]
        self.stdout.write(json.dumps({"event": target.pk, "tokens": tokens}))
