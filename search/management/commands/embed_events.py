from django.conf import settings
from django.core.management.base import BaseCommand

from search import embedder
from search.services import embed_stale_events


class Command(BaseCommand):
    help = "Embed every upcoming event that needs it. Downloads the model if missing."

    def handle(self, *args, **options):
        if not settings.SEMANTIC_SEARCH:
            self.stdout.write("semantic search is off; nothing to do")
            return
        # Also when nothing needs embedding: this process has to be able to search.
        embedder.download()
        total = 0
        while done := embed_stale_events():
            total += done
        self.stdout.write(f"embedded {total} events")
