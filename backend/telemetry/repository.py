from datetime import datetime

from django.db import IntegrityError, OperationalError, transaction
from django.utils import timezone

from .models import GpsReading, Vehicle

MOVEMENT_DECIMAL_PLACES = 6
MYSQL_DUPLICATE_KEY = 1062
MYSQL_DEADLOCK = 1213
MAX_WRITE_ATTEMPTS = 3


def _rounded_position(lat: float, lng: float) -> tuple[float, float]:
    return round(lat, MOVEMENT_DECIMAL_PLACES), round(lng, MOVEMENT_DECIMAL_PLACES)


def _update_snapshot(
    vehicle: Vehicle, lat: float, lng: float, timestamp: datetime
) -> None:
    received_at = timezone.now()
    if _rounded_position(vehicle.last_lat, vehicle.last_lng) != _rounded_position(
        lat, lng
    ):
        vehicle.last_moved_at = received_at
    vehicle.last_lat = lat
    vehicle.last_lng = lng
    vehicle.last_seen = received_at
    vehicle.last_reported_at = timestamp
    vehicle.save(
        update_fields=[
            "last_lat",
            "last_lng",
            "last_moved_at",
            "last_seen",
            "last_reported_at",
        ]
    )


def _store_snapshot(
    vehicle_id: str, lat: float, lng: float, timestamp: datetime
) -> Vehicle:
    locked_vehicles = Vehicle.objects.select_for_update()
    try:
        vehicle = locked_vehicles.get(pk=vehicle_id)
    except Vehicle.DoesNotExist:
        received_at = timezone.now()
        try:
            with transaction.atomic():
                return Vehicle.objects.create(
                    vehicle_id=vehicle_id,
                    last_lat=lat,
                    last_lng=lng,
                    last_seen=received_at,
                    last_reported_at=timestamp,
                    last_moved_at=received_at,
                    created_at=received_at,
                )
        except IntegrityError as exc:
            if exc.args[0] != MYSQL_DUPLICATE_KEY:
                raise
            # A concurrent first report won the insert. Lock its snapshot before updating.
            vehicle = locked_vehicles.get(pk=vehicle_id)

    _update_snapshot(vehicle, lat, lng, timestamp)
    return vehicle


def record_reading(
    *, vehicle_id: str, lat: float, lng: float, timestamp: datetime
) -> GpsReading:
    """Commit a validated report and its snapshot together, or propagate the database error."""
    for attempt in range(1, MAX_WRITE_ATTEMPTS + 1):
        try:
            with transaction.atomic():
                vehicle = _store_snapshot(vehicle_id, lat, lng, timestamp)
                return GpsReading.objects.create(
                    vehicle=vehicle,
                    lat=lat,
                    lng=lng,
                    recorded_at=timestamp,
                    received_at=vehicle.last_seen,
                )
        except OperationalError as exc:
            if exc.args[0] != MYSQL_DEADLOCK or attempt == MAX_WRITE_ATTEMPTS:
                raise
        except Vehicle.DoesNotExist:
            # A delete removed the duplicate-insert winner before the locking read.
            if attempt == MAX_WRITE_ATTEMPTS:
                raise


@transaction.atomic
def delete_vehicle(vehicle_id: str) -> bool:
    """Lock an exact ID and delete its snapshot and history. Return False if absent."""
    try:
        vehicle = Vehicle.objects.select_for_update().get(pk=vehicle_id)
    except Vehicle.DoesNotExist:
        return False
    vehicle.delete()
    return True


def load_vehicles(vehicle_id: str | None) -> list[Vehicle]:
    """Fetch current coordinates and clocks for matching IDs in one ordered query."""
    vehicles = Vehicle.objects.only(
        "vehicle_id", "last_lat", "last_lng", "last_seen", "last_moved_at"
    ).order_by("vehicle_id")
    if vehicle_id is not None:
        vehicles = vehicles.filter(pk=vehicle_id)
    return list(vehicles)
