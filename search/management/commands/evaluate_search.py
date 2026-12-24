"""Score each search method on the labelled queries in evaluation/.

Loads the test events inside a transaction and rolls it back, so nothing is kept.
"""

import json
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from accounts.models import User
from events.models import Event
from search import embedder
from search.metrics import ndcg_at_k, recall_at_k
from search.models import EventEmbedding
from search.services import search_events, text_for

DATA = Path(settings.BASE_DIR) / "evaluation"
METHODS = ["substring", "keyword", "semantic", "hybrid"]
TYPES = ["words", "meaning", "mixed"]


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def substring(events, query):
    """What GET /api/events?search= does: every word must appear somewhere."""
    for word in query.split():
        events = events.filter(
            Q(title__icontains=word)
            | Q(description__icontains=word)
            | Q(location__icontains=word)
        )
    return list(events.order_by("date_time", "id").values_list("id", flat=True)[:20])


class Command(BaseCommand):
    help = "Report Recall@5 and nDCG@10 for each search method."

    def add_arguments(self, parser):
        parser.add_argument("--labels", action="store_true", help="Print the labels to review.")

    def handle(self, *args, labels=False, **options):
        data, queries = load("events.json"), load("queries.json")
        if labels:
            titles = {event["id"]: event["title"] for event in data}
            for number, query in enumerate(queries, start=1):
                right = "; ".join(titles[i] for i in query["relevant"])
                self.stdout.write(f"{number}. **{query['q']}** ({query['type']}): {right}")
            return
        with transaction.atomic():
            self.report(data, queries)
            transaction.set_rollback(True)

    def report(self, data, queries):
        organizer = User.objects.create_user(
            email="search-evaluation@example.com", name="Evaluation", password=None
        )
        start = timezone.now() + timedelta(days=30)
        created = Event.objects.bulk_create(
            [
                Event(
                    title=item["title"],
                    description=item["description"],
                    location=item["location"],
                    capacity=10,
                    date_time=start + timedelta(minutes=item["id"]),
                    organizer=organizer,
                )
                for item in data
            ]
        )
        label_of = {event.pk: item["id"] for event, item in zip(created, data, strict=True)}
        vectors = embedder.embed_documents([text_for(event) for event in created])
        EventEmbedding.objects.bulk_create(
            [
                EventEmbedding(
                    event=event,
                    vector=vector,
                    model=embedder.MODEL,
                    content_hash="evaluation",
                    source_updated_at=event.updated_at,
                )
                for event, vector in zip(created, vectors, strict=True)
            ]
        )
        # Only the test events, whatever else the database holds.
        events = Event.objects.filter(organizer=organizer)

        scores = {method: {name: [] for name in ["all", *TYPES]} for method in METHODS}
        for query in queries:
            relevant = set(query["relevant"])
            for method in METHODS:
                if method == "substring":
                    ids = substring(events, query["q"])
                else:
                    used, results = search_events(query["q"], method, events=events)
                    if used != method:
                        raise CommandError("The model could not be used; no scores written.")
                    ids = [event.pk for event in results]
                found = [label_of[i] for i in ids]
                score = (recall_at_k(found, relevant, 5), ndcg_at_k(found, relevant, 10))
                scores[method]["all"].append(score)
                scores[method][query["type"]].append(score)

        for name in ["all", *TYPES]:
            count = len(scores["substring"][name])
            self.stdout.write(f"\n{name} queries ({count})")
            self.stdout.write("| Method | Recall@5 | nDCG@10 |\n|---|---|---|")
            for method in METHODS:
                recall, ndcg = (sum(column) / count for column in zip(*scores[method][name], strict=True))
                self.stdout.write(f"| {method} | {recall:.2f} | {ndcg:.2f} |")
