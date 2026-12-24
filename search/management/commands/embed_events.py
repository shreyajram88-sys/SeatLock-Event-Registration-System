from django.core.management.base import BaseCommand

from search.services import embed_stale_events


class Command(BaseCommand):
    help = "Embed every upcoming event that needs it. Downloads the model if missing."

    def handle(self, *args, **options):
        total = 0
        while done := embed_stale_events():
            total += done
        self.stdout.write(f"embedded {total} events")
