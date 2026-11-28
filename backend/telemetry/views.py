from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from .repository import delete_vehicle, record_reading
from .serializers import GpsInputSerializer, ReadingSerializer, SnapshotSerializer
from .snapshots import current_snapshots
from .stream import notify_change
from .vehicle_path import decode_vehicle_id


@api_view(["POST"])
def gps(request: Request) -> Response:
    """Validate a JSON report, commit it, and return its device and receipt timestamps."""
    if request.stream is None or request.data is None:
        raise ValidationError({"body": "El cuerpo debe ser un objeto JSON"})
    report = GpsInputSerializer(data=request.data)
    report.is_valid(raise_exception=True)
    reading = record_reading(**report.validated_data)
    notify_change()
    return Response(ReadingSerializer(reading).data, status=status.HTTP_201_CREATED)


@api_view(["GET"])
def vehicles(request: Request) -> Response:
    """Return the ordered fleet as of this request."""
    return Response(SnapshotSerializer(current_snapshots(), many=True).data)


@api_view(["GET", "DELETE"])
def vehicle_detail(request: Request, segment: str) -> Response:
    """Read or remove one exact vehicle and return 404 when absent."""
    vehicle_id = decode_vehicle_id(segment)
    if request.method == "DELETE":
        if not delete_vehicle(vehicle_id):
            raise NotFound()
        notify_change()
        return Response(status=status.HTTP_204_NO_CONTENT)
    snapshots = current_snapshots(vehicle_id)
    if not snapshots:
        raise NotFound()
    return Response(SnapshotSerializer(snapshots[0]).data)
