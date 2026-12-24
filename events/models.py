from django.conf import settings
from django.contrib.postgres.indexes import GinIndex, OpClass
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Upper


class Event(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active"
        CANCELLED = "cancelled"

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    date_time = models.DateTimeField()
    location = models.CharField(max_length=200)
    capacity = models.PositiveIntegerField()
    confirmed_count = models.PositiveIntegerField(default=0)
    organizer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="events"
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(capacity__gte=1), name="event_capacity_positive"),
            models.CheckConstraint(
                condition=Q(confirmed_count__lte=F("capacity")),
                name="event_confirmed_within_capacity",
            ),
            models.CheckConstraint(
                condition=Q(status__in=["active", "cancelled"]), name="event_status_valid"
            ),
        ]
        indexes = [
            models.Index(fields=["date_time", "id"], name="event_date_idx"),
            # Search is UPPER(column) LIKE '%word%', which a B-tree can't serve.
            GinIndex(OpClass(Upper("title"), name="gin_trgm_ops"), name="event_title_trgm"),
            GinIndex(OpClass(Upper("description"), name="gin_trgm_ops"), name="event_desc_trgm"),
            GinIndex(OpClass(Upper("location"), name="gin_trgm_ops"), name="event_loc_trgm"),
        ]

    def __str__(self):
        return self.title
