from datetime import timedelta

import pytest
from django.utils import timezone

pytestmark = pytest.mark.django_db


def titles(response):
    return [e["title"] for e in response.json()["results"]]


def test_lists_upcoming_active_events_soonest_first(client, make_event):
    now = timezone.now()
    make_event(title="later", date_time=now + timedelta(days=9))
    make_event(title="soon", date_time=now + timedelta(days=1))
    make_event(title="past", date_time=now - timedelta(days=1))
    make_event(title="off", status="cancelled")
    assert titles(client.get("/api/events")) == ["soon", "later"]


@pytest.mark.parametrize("term", ["rust", "RUST", "workshop", "pune"])
def test_search_matches_title_description_location(client, make_event, term):
    make_event()
    make_event(title="Rust Night", description="A workshop", location="Pune")
    assert titles(client.get("/api/events", {"search": term})) == ["Rust Night"]


def test_pagination_defaults_to_20_and_caps_at_100(client, make_event):
    for i in range(101):
        make_event(title=f"e{i}")
    assert len(client.get("/api/events").json()["results"]) == 20
    assert len(client.get("/api/events", {"page_size": 500}).json()["results"]) == 100
    assert client.get("/api/events").json()["count"] == 101


def test_detail_shape_and_remaining_seats(client, make_event, organizer):
    event = make_event(capacity=10, confirmed_count=4)
    body = client.get(f"/api/events/{event.pk}").json()
    assert set(body) == {
        "id",
        "title",
        "description",
        "date_time",
        "location",
        "capacity",
        "remaining_seats",
        "status",
        "organizer",
    }
    assert body["remaining_seats"] == 6
    assert body["organizer"] == {"id": organizer.pk, "name": organizer.name}


def test_detail_shows_cancelled_and_past_events(client, make_event):
    event = make_event(status="cancelled", date_time=timezone.now() - timedelta(days=1))
    assert client.get(f"/api/events/{event.pk}").status_code == 200


@pytest.mark.parametrize("path", ["/api/events/999999", "/api/events/99999999999999999999"])
def test_unknown_id_is_404(client, path):
    assert client.get(path).status_code == 404


def test_nul_in_search_is_not_a_server_error(client, make_event):
    make_event()
    assert client.get("/api/events", {"search": "a\x00b"}).status_code == 400


def test_list_does_not_query_per_event(client, make_event, django_assert_max_num_queries):
    for i in range(5):
        make_event(title=f"e{i}")
    with django_assert_max_num_queries(2):
        assert len(client.get("/api/events").json()["results"]) == 5


def test_anonymous_cannot_delete(client, make_event):
    assert client.delete(f"/api/events/{make_event().pk}").status_code in (401, 405)


def test_search_is_limited_to_100_characters(client, db):
    assert client.get("/api/events", {"search": "a" * 100}).status_code == 200
    response = client.get("/api/events", {"search": "a " * 50 + "b"})
    assert response.status_code == 400 and "search" in response.json()["errors"]
