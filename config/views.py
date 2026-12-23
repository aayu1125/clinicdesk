import logging

from django.db import connection
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

logger = logging.getLogger(__name__)


@never_cache
@require_safe
def healthz(request):
    """Report whether the app can reach the database. Needs no login."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        # Log the real error for us, but never show it to the caller.
        logger.exception("Health check failed: database is not reachable")
        return JsonResponse({"status": "error"}, status=503)
    return JsonResponse({"status": "ok"})
