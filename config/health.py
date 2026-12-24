from django.db import DatabaseError, connection
from django.http import JsonResponse


def healthz(request):
    """Is the process up? No database, so frequent pings don't keep it awake."""
    return JsonResponse({"status": "ok"})


def readyz(request):
    """Can the process serve requests?"""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except DatabaseError:
        return JsonResponse(
            {"detail": "Database unavailable.", "code": "unavailable"}, status=503
        )
    return JsonResponse({"status": "ok"})
