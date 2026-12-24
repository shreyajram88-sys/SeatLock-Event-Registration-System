import logging
from datetime import timedelta

import pytest
from django.utils import timezone

from search import embedder
from search.services import embed_stale_events, reciprocal_rank_fusion

pytestmark = pytest.mark.django_db


def search(client, q, mode=None):
    params = {"q": q} | ({"mode": mode} if mode else {})
    return client.get("/api/events/search", params)


def titles(response):
    return [event["title"] for event in response.json()["results"]]


def test_keyword_ranks_a_title_match_first(client, make_event):
    make_event(title="Evening talk", description="about python")
    make_event(title="Python workshop", description="hands on")
    make_event(title="Pottery", description="clay")
    assert titles(search(client, "python", "keyword")) == ["Python workshop", "Evening talk"]


def test_keyword_needs_only_some_of_the_words(client, make_event):
    make_event(title="Python workshop", description="")
    assert titles(search(client, "python for absolute beginners", "keyword"))


def test_semantic_orders_by_closeness_of_meaning(client, make_event):
    make_event(title="Jazz night", description="concert")
    make_event(title="Python bootcamp", description="programming")
    embed_stale_events()
    assert titles(search(client, "coding", "semantic"))[0] == "Python bootcamp"


def test_hybrid_is_the_default_and_finds_words_and_meaning(client, make_event):
    make_event(title="Python bootcamp", description="programming")
    make_event(title="Baking", description="food for coding breaks")
    make_event(title="Jazz night", description="concert")
    embed_stale_events()
    response = search(client, "coding")
    assert response.json()["mode"] == "hybrid"
    assert set(titles(response)[:2]) == {"Python bootcamp", "Baking"}


def test_fusion_adds_the_reciprocal_ranks():
    # 2 is second in both lists: 2/62 beats 1's single 1/61.
    assert reciprocal_rank_fusion([[1, 2], [3, 2]]) == [2, 1, 3]


def test_cancelled_and_past_events_never_appear(client, make_event):
    make_event(title="Python cancelled")
    make_event(title="Python past")
    embed_stale_events()
    from events.models import Event

    Event.objects.filter(title="Python cancelled").update(status="cancelled")
    Event.objects.filter(title="Python past").update(date_time=timezone.now() - timedelta(days=1))
    for mode in ["keyword", "semantic", "hybrid"]:
        assert titles(search(client, "python", mode)) == []


def test_an_event_not_yet_embedded_is_found_by_words(client, make_event):
    make_event(title="Python workshop")
    assert titles(search(client, "python")) == ["Python workshop"]


def test_model_failure_falls_back_to_words(client, make_event, monkeypatch, caplog):
    make_event(title="Python workshop")

    def broken(text):
        raise ValueError("model files missing")

    monkeypatch.setattr(embedder, "embed_query", broken)
    with caplog.at_level(logging.WARNING, logger="seatlock"):
        response = search(client, "python")
    assert response.json()["mode"] == "keyword" and titles(response) == ["Python workshop"]
    assert any("words only" in r.getMessage() for r in caplog.records)


def test_semantic_search_can_be_switched_off(client, make_event, settings, fake_embedder):
    settings.SEMANTIC_SEARCH = False
    make_event(title="Python workshop")
    assert search(client, "python").json()["mode"] == "keyword"


@pytest.mark.parametrize("query", ["!!! ??? ...", "a", "& | ! ( ) :*", "'\" \\"])
def test_odd_queries_do_not_crash(client, make_event, query):
    make_event()
    assert search(client, query).status_code == 200


@pytest.mark.parametrize(
    "params", [{}, {"q": ""}, {"q": "x" * 201}, {"q": "a\x00b"}, {"q": "a", "mode": "magic"}]
)
def test_bad_parameters_are_400(client, params):
    assert client.get("/api/events/search", params).status_code == 400


def test_thirty_first_search_in_a_minute_is_429(client):
    assert {search(client, "python").status_code for _ in range(30)} == {200}
    assert search(client, "python").status_code == 429
