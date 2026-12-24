from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from events.models import Event

TEXT_FIELDS = {"title", "description", "location"}


@receiver(post_save, sender=Event, dispatch_uid="search_embed_on_save")
def queue_embedding(sender, instance, update_fields, **kwargs):
    if update_fields is None or TEXT_FIELDS & set(update_fields):
        from search.services import drop_outdated_embedding

        drop_outdated_embedding(instance)
        # A broker failure is logged, not raised; the sweep catches up.
        transaction.on_commit(_kick_worker, robust=True)


def _kick_worker() -> None:
    from search.tasks import embed_events

    embed_events.delay()
