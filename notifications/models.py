from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


class OutboxMessage(models.Model):
    """An email waiting to be sent, saved in the same transaction as its cause."""

    class Kind(models.TextChoices):
        REGISTRATION_CONFIRMED = "registration_confirmed"
        REGISTRATION_WAITLISTED = "registration_waitlisted"
        WAITLIST_PROMOTED = "waitlist_promoted"
        REGISTRATION_CANCELLED = "registration_cancelled"
        EVENT_CANCELLED = "event_cancelled"
        EVENT_UPDATED = "event_updated"

    kind = models.CharField(max_length=40, choices=Kind.choices)
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    context = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)
    next_attempt_at = models.DateTimeField(default=timezone.now)
    sent_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    last_error = models.TextField(blank=True)

    class Meta:
        indexes = [
            models.Index(
                # In send order, and without the sent rows that pile up.
                fields=["id"],
                condition=Q(sent_at__isnull=True),
                name="outbox_unsent_idx",
            )
        ]

    def __str__(self):
        return f"{self.kind} -> {self.recipient_id}"
