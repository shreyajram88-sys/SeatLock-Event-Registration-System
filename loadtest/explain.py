"""Print PostgreSQL's plan for the main queries, on a large made-up data set.

Run against an empty, migrated database that you can throw away:
    $env:POSTGRES_DB = "seatlock_explain"; python loadtest/explain.py
"""

import os
import pathlib
import sys

import django

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from django.db import connection  # noqa: E402
from django.db.models import Exists, OuterRef, Q  # noqa: E402
from django.utils import timezone  # noqa: E402

from events.models import Event  # noqa: E402
from notifications.models import OutboxMessage  # noqa: E402
from registrations.models import Registration  # noqa: E402

# 10,000 events, 100,000 registrations, 105,000 outbox rows (5,000 unsent).
SEED = """
INSERT INTO accounts_user (password, is_superuser, email, name, role, is_active, is_staff,
                           created_at)
SELECT '!', false, 'u' || i || '@example.com', 'U', 'attendee', true, false, now()
FROM generate_series(1, 20000) i;

INSERT INTO events_event (title, description, date_time, location, capacity, confirmed_count,
                          status, organizer_id, created_at, updated_at)
SELECT 'Event ' || md5(i::text), 'About ' || md5((i * 7)::text),
       now() + (i - 5000) * interval '1 hour', 'City ' || (i % 50), 100, 0, 'active',
       (SELECT min(id) FROM accounts_user), now(), now()
FROM generate_series(1, 10000) i;

INSERT INTO registrations_registration (user_id, event_id, status, registered_at, updated_at)
SELECT u.id, e.id,
       CASE WHEN n <= 100 THEN 'confirmed' ELSE 'waitlisted' END,
       now() - (100000 - n) * interval '1 second', now()
FROM (SELECT id, row_number() OVER (ORDER BY id) - 1 AS r FROM accounts_user) u
CROSS JOIN LATERAL generate_series(0, 4) k
JOIN (SELECT id, row_number() OVER (ORDER BY id) - 1 AS r FROM events_event) e
  ON e.r = CASE WHEN k = 0 THEN 9000 ELSE (u.r * 5 + k) % 10000 END
CROSS JOIN LATERAL (SELECT u.r * 5 + k + 1 AS n) x
ON CONFLICT DO NOTHING;

INSERT INTO notifications_outboxmessage (kind, recipient_id, context, created_at,
                                         next_attempt_at, sent_at, attempts, last_error)
SELECT 'registration_confirmed', (SELECT min(id) FROM accounts_user) + (i % 20000), '{}',
       now(), now(), CASE WHEN i <= 100000 THEN now() END, 0, ''
FROM generate_series(1, 105000) i;
"""


def queries():
    now = timezone.now()
    upcoming = (
        Event.objects.filter(status="active", date_time__gt=now)
        .select_related("organizer")
        .order_by("date_time", "id")
    )
    word = Event.objects.order_by("-id").values_list("title", flat=True)[0][6:14]
    search = upcoming.filter(
        Q(title__icontains=word)
        | Q(description__icontains=word)
        | Q(location__icontains=word)
    )
    hot = Event.objects.order_by("id")[9000]
    user = Registration.objects.filter(event=hot).values_list("user_id", flat=True)[0]
    older = OutboxMessage.objects.filter(
        recipient=OuterRef("recipient"),
        id__lt=OuterRef("id"),
        sent_at__isnull=True,
        attempts__lt=5,
    )
    return {
        "Event list, first page": upcoming[:20],
        "Event search": search[:20],
        "My registrations": Registration.objects.filter(user_id=user)
        .select_related("event")
        .order_by("-registered_at", "-id")[:20],
        "Next on the waitlist": Registration.objects.filter(
            event=hot, status="waitlisted"
        ).order_by("registered_at", "id")[:1],
        "Next email to send": OutboxMessage.objects.filter(
            ~Exists(older), sent_at__isnull=True, attempts__lt=5, next_attempt_at__lte=now
        ).order_by("id")[:1],
    }


def main():
    if Event.objects.exists():
        if "--keep" not in sys.argv:
            sys.exit("The database already has events. Use an empty one, or pass --keep.")
    else:
        with connection.cursor() as cursor:
            cursor.execute(SEED)
            # What autovacuum does in a running system: refresh statistics and
            # merge newly inserted rows into the trigram indexes.
            cursor.execute("VACUUM ANALYZE")
    for name, queryset in queries().items():
        print(f"\n=== {name}")
        print(queryset.explain(analyze=True, buffers=True))


if __name__ == "__main__":
    main()
