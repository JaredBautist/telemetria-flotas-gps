from datetime import datetime
from typing import Literal

DEFAULT_MOVING_WINDOW_SECONDS = 60
DEFAULT_NO_SIGNAL_SECONDS = 120
VehicleStatus = Literal["En movimiento", "Detenido", "Sin señal"]


def compute_status(
    last_seen: datetime,
    last_moved_at: datetime,
    now: datetime,
    *,
    moving_window_seconds: int = DEFAULT_MOVING_WINDOW_SECONDS,
    no_signal_seconds: int = DEFAULT_NO_SIGNAL_SECONDS,
) -> VehicleStatus:
    """Classify a vehicle at read time using its UTC receipt and movement clocks."""
    if (now - last_seen).total_seconds() > no_signal_seconds:
        return "Sin señal"
    if (now - last_moved_at).total_seconds() <= moving_window_seconds:
        return "En movimiento"
    return "Detenido"
