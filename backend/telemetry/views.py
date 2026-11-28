from django.conf import settings
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from .repository import delete_vehicle, record_reading
from .serializers import GpsInputSerializer, ReadingSerializer, SnapshotSerializer
from .snapshots import Snapshot, read_snapshots
from .vehicle_path import decode_vehicle_id


@api_view(["POST"])
def gps(request: Request) -> Response:
    """Validate a JSON report, commit it, and return its device and receipt timestamps."""
    if request.stream is None or request.data is None:
        raise ValidationError({"body": "El cuerpo debe ser un objeto JSON"})
    report = GpsInputSerializer(data=request.data)
    report.is_valid(raise_exception=True)
    reading = record_reading(**report.validated_data)
    return Response(ReadingSerializer(reading).data, status=status.HTTP_201_CREATED)


def _snapshots(vehicle_id: str | None = None) -> list[Snapshot]:
    return read_snapshots(
        vehicle_id,
        clock=timezone.now,
        moving_window_seconds=settings.MOVING_WINDOW_SECONDS,
        no_signal_seconds=settings.NO_SIGNAL_SECONDS,
    )


@api_view(["GET"])
def vehicles(request: Request) -> Response:
    """Return the ordered fleet as of this request."""
    return Response(SnapshotSerializer(_snapshots(), many=True).data)


@api_view(["GET", "DELETE"])
def vehicle_detail(request: Request, segment: str) -> Response:
    """Read or remove one exact vehicle and return 404 when absent."""
    vehicle_id = decode_vehicle_id(segment)
    if request.method == "DELETE":
        if not delete_vehicle(vehicle_id):
            raise NotFound()
        return Response(status=status.HTTP_204_NO_CONTENT)
    snapshots = _snapshots(vehicle_id)
    if not snapshots:
        raise NotFound()
    return Response(SnapshotSerializer(snapshots[0]).data)
