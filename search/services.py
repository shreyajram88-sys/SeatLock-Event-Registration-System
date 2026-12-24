"""Searching events, and keeping their embeddings up to date."""

import hashlib
import logging
import re

from django.conf import settings
from django.contrib.postgres.search import SearchQuery, SearchRank, SearchVector
from django.db.models import F, Q
from django.utils import timezone
from pgvector.django import CosineDistance

from events.models import Event
from search import embedder
from search.models import EventEmbedding

logger = logging.getLogger("seatlock.search")

MODES = ["hybrid", "keyword", "semantic"]
CANDIDATES = 50  # How many of each ranking are merged.
RRF_K = 60  # The usual constant; it damps the lead of the very top ranks.
MAX_TERMS = 30


def keyword_ids(events, query: str, limit: int = CANDIDATES) -> list[int]:
    """Full-text search. Any word may match; better matches rank higher."""
    terms = re.findall(r"\w+", query)[:MAX_TERMS]
    if not terms:
        return []
    wanted = SearchQuery(terms[0], config="english")
    for term in terms[1:]:
        wanted |= SearchQuery(term, config="english")
    document = (
        SearchVector("title", weight="A", config="english")
        + SearchVector("location", weight="B", config="english")
        + SearchVector("description", weight="C", config="english")
    )
    return list(
        events.annotate(document=document, rank=SearchRank(document, wanted))
        .filter(document=wanted)
        .order_by("-rank", "date_time", "id")
        .values_list("id", flat=True)[:limit]
    )


def semantic_ids(events, vector: list[float], limit: int = CANDIDATES) -> list[int]:
    """The events closest in meaning. Exact search: no approximate index."""
    return list(
        EventEmbedding.objects.filter(event__in=events, model=embedder.MODEL)
        .order_by(CosineDistance("vector", vector), "event_id")
        .values_list("event_id", flat=True)[:limit]
    )


def reciprocal_rank_fusion(rankings: list[list[int]]) -> list[int]:
    """Merge rankings by position only, so their scores need not be comparable."""
    scores: dict[int, float] = {}
    for ranking in rankings:
        for position, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0) + 1 / (RRF_K + position)
    return sorted(scores, key=lambda item: (-scores[item], item))


def search_events(
    query: str, mode: str = "hybrid", limit: int = 20, events=None
) -> tuple[str, list[Event]]:
    """Return (the mode actually used, matching events in order)."""
    events = upcoming_events() if events is None else events
    vector = None
    if mode != "keyword":
        if settings.SEMANTIC_SEARCH:
            try:
                vector = embedder.embed_query(query)
            except Exception as error:  # Search must still answer without the model.
                logger.warning("searching by words only, model failed: %s", type(error).__name__)
        if vector is None:
            mode = "keyword"
    if mode == "keyword":
        ids = keyword_ids(events, query)
    elif mode == "semantic":
        ids = semantic_ids(events, vector)
    else:
        ids = reciprocal_rank_fusion([keyword_ids(events, query), semantic_ids(events, vector)])
    found = Event.objects.select_related("organizer").in_bulk(ids[:limit])
    return mode, [found[i] for i in ids[:limit] if i in found]


def upcoming_events():
    return Event.objects.filter(status=Event.Status.ACTIVE, date_time__gt=timezone.now())


def text_for(event: Event) -> str:
    return f"{event.title}\n{event.location}\n{event.description}"


def content_hash(event: Event) -> str:
    return hashlib.sha256(text_for(event).encode()).hexdigest()


def drop_outdated_embedding(event: Event) -> None:
    """So an edited event is never ranked by its old text while it waits."""
    EventEmbedding.objects.filter(event_id=event.pk).exclude(
        content_hash=content_hash(event)
    ).delete()


def embed_stale_events(limit: int = 100) -> int:
    """Embed events that are new or whose text changed. Returns how many."""
    if not settings.SEMANTIC_SEARCH:
        return 0
    candidates = list(
        upcoming_events()
        .filter(
            Q(embedding__isnull=True)
            | Q(embedding__source_updated_at__lt=F("updated_at"))
            | ~Q(embedding__model=embedder.MODEL)
        )
        .select_related("embedding")
        .order_by("id")[:limit]
    )
    changed = []
    for event in candidates:
        digest = content_hash(event)
        existing = getattr(event, "embedding", None)
        if existing and existing.content_hash == digest and existing.model == embedder.MODEL:
            # Something else changed, such as the seat count: just note it was checked.
            EventEmbedding.objects.filter(pk=event.pk).update(source_updated_at=event.updated_at)
        else:
            changed.append((event, digest))
    if not changed:
        return 0
    vectors = embedder.embed_documents([text_for(event) for event, _ in changed])
    for (event, digest), vector in zip(changed, vectors, strict=True):
        EventEmbedding.objects.update_or_create(
            event_id=event.pk,
            defaults={
                "vector": vector,
                "model": embedder.MODEL,
                "content_hash": digest,
                "source_updated_at": event.updated_at,
            },
        )
    return len(changed)
