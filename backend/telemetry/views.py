from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from .repository import record_reading
from .serializers import GpsInputSerializer, ReadingSerializer


@api_view(["POST"])
def gps(request: Request) -> Response:
    """Validate a JSON report, commit it, and return its device and receipt timestamps."""
    if request.stream is None or request.data is None:
        raise ValidationError({"body": "El cuerpo debe ser un objeto JSON"})
    report = GpsInputSerializer(data=request.data)
    report.is_valid(raise_exception=True)
    reading = record_reading(**report.validated_data)
    return Response(ReadingSerializer(reading).data, status=status.HTTP_201_CREATED)
