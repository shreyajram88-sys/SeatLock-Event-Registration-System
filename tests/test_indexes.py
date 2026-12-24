import pytest
from django.db import connection

pytestmark = pytest.mark.django_db


def indexes(table):
    with connection.cursor() as cursor:
        cursor.execute("SELECT indexname FROM pg_indexes WHERE tablename = %s", [table])
        return {name for (name,) in cursor.fetchall()}


def test_search_has_trigram_indexes():
    assert {"event_title_trgm", "event_desc_trgm", "event_loc_trgm"} <= indexes("events_event")


def test_outbox_index_covers_only_unsent_rows_in_send_order():
    names = indexes("notifications_outboxmessage")
    assert "outbox_unsent_idx" in names and "outbox_due_idx" not in names
