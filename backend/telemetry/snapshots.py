from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from django.conf import settings
from django.utils import timezone

from .repository import load_vehicles
from .status import VehicleStatus, compute_status


@dataclass(frozen=True)
class Snapshot:
    vehicle_id: str
    last_lat: float
    last_lng: float
    last_seen: datetime
    status: VehicleStatus


def read_snapshots(
    vehicle_id: str | None,
    *,
    clock: Callable[[], datetime],
    moving_window_seconds: int,
    no_signal_seconds: int,
) -> list[Snapshot]:
    """Return the matching snapshots in ID order, classified at one server instant."""
    vehicles = load_vehicles(vehicle_id)
    now = clock()
    return [
        Snapshot(
            vehicle_id=vehicle.vehicle_id,
            last_lat=vehicle.last_lat,
            last_lng=vehicle.last_lng,
            last_seen=vehicle.last_seen,
            status=compute_status(
                vehicle.last_seen,
                vehicle.last_moved_at,
                now,
                moving_window_seconds=moving_window_seconds,
                no_signal_seconds=no_signal_seconds,
            ),
        )
        for vehicle in vehicles
    ]


def current_snapshots(vehicle_id: str | None = None) -> list[Snapshot]:
    """Read snapshots now with the configured status thresholds."""
    return read_snapshots(
        vehicle_id,
        clock=timezone.now,
        moving_window_seconds=settings.MOVING_WINDOW_SECONDS,
        no_signal_seconds=settings.NO_SIGNAL_SECONDS,
    )
