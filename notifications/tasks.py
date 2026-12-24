from celery import shared_task

from notifications.services import send_pending


@shared_task
def send_pending_emails() -> int:
    return send_pending()
