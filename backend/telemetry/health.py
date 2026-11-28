from django.db import DatabaseError, connection
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .errors import DatabaseUnavailable


@api_view(["GET"])
def health(request):
    """Return readiness after a successful database round trip, or HTTP 503."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except DatabaseError as exc:
        raise DatabaseUnavailable() from exc
    return Response({"status": "ok"})
