from django.db import models
from pgvector.django import VectorField

from events.models import Event
from search.embedder import DIMENSIONS


class EventEmbedding(models.Model):
    event = models.OneToOneField(
        Event, on_delete=models.CASCADE, primary_key=True, related_name="embedding"
    )
    vector = VectorField(dimensions=DIMENSIONS)
    model = models.CharField(max_length=100)
    content_hash = models.CharField(max_length=64)
    # The event's updated_at when its text was read, so a later edit shows as stale.
    source_updated_at = models.DateTimeField()

    def __str__(self):
        return f"embedding of event {self.event_id}"
