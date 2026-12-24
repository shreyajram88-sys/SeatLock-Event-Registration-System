from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone

from events.models import Event
from search.models import EventEmbedding
from search.services import embed_stale_events

pytestmark = pytest.mark.django_db


def test_creating_and_editing_text_queues_embedding_after_commit(
    as_user, organizer, make_event, embed_kick, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        event = make_event()
        embed_kick.assert_not_called()
    embed_kick.assert_called_once()
    embed_kick.reset_mock()
    with django_capture_on_commit_callbacks(execute=True):
        url = f"/api/events/{event.pk}"
        as_user(organizer).patch(url, {"capacity": 20}, format="json")
    embed_kick.assert_not_called()
    with django_capture_on_commit_callbacks(execute=True):
        as_user(organizer).patch(url, {"title": "Jazz night"}, format="json")
    embed_kick.assert_called_once()


def test_broker_failure_does_not_fail_event_creation(
    make_event, embed_kick, django_capture_on_commit_callbacks
):
    embed_kick.side_effect = ConnectionError("redis down")
    with django_capture_on_commit_callbacks(execute=True):
        assert make_event().pk


def test_sweep_embeds_new_events_once(make_event, fake_embedder):
    make_event()
    assert embed_stale_events() == 1 and embed_stale_events() == 0
    assert fake_embedder.documents == 1


def test_only_a_text_change_is_embedded_again(make_event, fake_embedder):
    event = make_event()
    embed_stale_events()
    event.confirmed_count = 1
    event.save(update_fields=["confirmed_count", "updated_at"])
    assert embed_stale_events() == 0
    before = EventEmbedding.objects.get().content_hash
    event.title = "Jazz night"
    event.save(update_fields=["title", "updated_at"])
    assert embed_stale_events() == 1
    assert EventEmbedding.objects.get().content_hash != before


def test_an_edit_made_while_embedding_is_not_lost(make_event, fake_embedder):
    event = make_event()

    def edit_meanwhile():
        Event.objects.filter(pk=event.pk).update(title="Changed", updated_at=timezone.now())

    fake_embedder.during = edit_meanwhile
    embed_stale_events()
    fake_embedder.during = None
    assert embed_stale_events() == 1


def test_past_and_cancelled_events_are_skipped(make_event):
    make_event(status="cancelled")
    make_event(date_time=timezone.now() - timedelta(days=1))
    assert embed_stale_events() == 0


def test_nothing_is_embedded_when_semantic_search_is_off(make_event, fake_embedder, settings):
    settings.SEMANTIC_SEARCH = False
    make_event()
    assert embed_stale_events() == 0 and fake_embedder.documents == 0


def test_a_text_edit_drops_the_old_embedding_at_once(as_user, organizer, make_event):
    event = make_event(title="Jazz concert")
    embed_stale_events()
    url = f"/api/events/{event.pk}"
    as_user(organizer).patch(url, {"capacity": 20}, format="json")
    assert EventEmbedding.objects.count() == 1
    as_user(organizer).patch(url, {"title": "Python programming"}, format="json")
    assert EventEmbedding.objects.count() == 0


def test_the_command_fetches_the_model_even_with_nothing_to_embed(fake_embedder):
    call_command("embed_events")
    assert fake_embedder.downloads == 1
