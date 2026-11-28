import re
from datetime import UTC, datetime, timedelta
from decimal import ROUND_DOWN, Decimal, localcontext
from typing import Never

from rest_framework import serializers

# fromisoformat also accepts arbitrary separators and normalizes offset minutes above 59.
ISO_DATE_TIME = re.compile(
    r"(?P<date>[\dW-]+)[Tt ](?P<clock>\d{2}(?::?\d{2}){0,2})"
    r"(?:[.,](?P<fraction>\d+))?(?P<offset>Z|[+-]\d{2}(?::?[0-5]\d)?)?",
    re.ASCII,
)
MYSQL_MIN_YEAR = 1000
MAX_VEHICLE_ID_LENGTH = 64
MICROSECONDS_BY_CLOCK_DIGITS = {2: 3_600_000_000, 4: 60_000_000, 6: 1_000_000}


class GpsField(serializers.Field):
    default_error_messages = {
        "required": "El campo '{field}' es obligatorio",
        "null": "El campo '{field}' no puede ser nulo",
    }

    def fail(self, key: str, **kwargs: object) -> Never:
        """Include the bound JSON property name in DRF's validation error."""
        super().fail(key, field=self.field_name, **kwargs)


class VehicleIdField(GpsField):
    def to_internal_value(self, value: object) -> str:
        if not isinstance(value, str):
            raise serializers.ValidationError("El campo 'vehicle_id' debe ser texto")
        vehicle_id = value.strip()
        if not 1 <= len(vehicle_id) <= MAX_VEHICLE_ID_LENGTH:
            raise serializers.ValidationError(
                f"El campo 'vehicle_id' debe tener entre 1 y {MAX_VEHICLE_ID_LENGTH} caracteres"
            )
        try:
            vehicle_id.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise serializers.ValidationError(
                "El campo 'vehicle_id' debe contener texto Unicode válido"
            ) from exc
        return vehicle_id


class CoordinateField(GpsField):
    def __init__(self, limit: int) -> None:
        super().__init__()
        self.limit = limit

    def to_internal_value(self, value: object) -> float:
        if isinstance(value, bool) or not isinstance(value, (float, int)):
            raise serializers.ValidationError(
                f"El campo '{self.field_name}' debe ser un número"
            )
        # Check before conversion to handle very large JSON integers as well as NaN and infinities.
        if not -self.limit <= value <= self.limit:
            raise serializers.ValidationError(
                f"El campo '{self.field_name}' debe estar entre {-self.limit} y {self.limit}"
            )
        return float(value)


def _parse_device_time(parts: re.Match[str]) -> datetime:
    clock = parts["clock"]
    instant = datetime.fromisoformat(f"{parts['date']}T{clock}{parts['offset'] or ''}")
    if not parts["fraction"]:
        return instant
    unit = MICROSECONDS_BY_CLOCK_DIGITS[len(clock.replace(":", ""))]
    # Truncate to storage precision even for a fraction arbitrarily close to the next unit.
    with localcontext(rounding=ROUND_DOWN, prec=28):
        microseconds = int(Decimal("0." + parts["fraction"]) * unit)
    return instant + timedelta(microseconds=microseconds)


class DeviceTimeField(GpsField):
    def to_internal_value(self, value: object) -> datetime:
        """Parse an ISO date and time, default a missing offset to UTC, and validate storage bounds."""
        parts = ISO_DATE_TIME.fullmatch(value) if isinstance(value, str) else None
        if parts is None:
            raise serializers.ValidationError(
                "El campo 'timestamp' debe ser una fecha y hora ISO 8601"
            )
        try:
            recorded_at = _parse_device_time(parts)
            utc = (
                recorded_at.astimezone(UTC)
                if recorded_at.tzinfo
                else recorded_at.replace(tzinfo=UTC)
            )
        except (ValueError, OverflowError) as exc:
            raise serializers.ValidationError(
                "El campo 'timestamp' debe ser una fecha y hora válida"
            ) from exc
        if utc.year < MYSQL_MIN_YEAR:
            raise serializers.ValidationError(
                "El campo 'timestamp' debe estar entre los años 1000 y 9999 en UTC"
            )
        return utc


class GpsInputSerializer(serializers.Serializer):
    vehicle_id = VehicleIdField()
    lat = CoordinateField(90)
    lng = CoordinateField(180)
    timestamp = DeviceTimeField()

    def to_internal_value(self, payload: object) -> dict[str, str | float | datetime]:
        if not isinstance(payload, dict):
            raise serializers.ValidationError(
                {"body": "El cuerpo debe ser un objeto JSON"}
            )
        return super().to_internal_value(payload)


class ReadingSerializer(serializers.Serializer):
    vehicle_id = serializers.CharField()
    lat = serializers.FloatField()
    lng = serializers.FloatField()
    timestamp = serializers.DateTimeField(source="recorded_at", default_timezone=UTC)
    received_at = serializers.DateTimeField(default_timezone=UTC)


class SnapshotSerializer(serializers.Serializer):
    vehicle_id = serializers.CharField()
    last_lat = serializers.FloatField()
    last_lng = serializers.FloatField()
    last_seen = serializers.DateTimeField(default_timezone=UTC)
    status = serializers.CharField()
