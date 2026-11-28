from django.db import models


class Vehicle(models.Model):
    """Latest accepted position and server clocks for an exact vehicle ID."""

    vehicle_id = models.CharField(
        max_length=64, primary_key=True, db_collation="utf8mb4_0900_bin"
    )
    last_lat = models.FloatField()
    last_lng = models.FloatField()
    last_seen = models.DateTimeField()
    last_reported_at = models.DateTimeField()
    last_moved_at = models.DateTimeField()
    created_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(last_lat__range=(-90, 90)), name="vehicle_lat_range"
            ),
            models.CheckConstraint(
                condition=models.Q(last_lng__range=(-180, 180)),
                name="vehicle_lng_range",
            ),
        ]


class GpsReading(models.Model):
    """A device report with independent device and receipt timestamps."""

    vehicle = models.ForeignKey(
        Vehicle, on_delete=models.CASCADE, related_name="readings", db_index=False
    )
    lat = models.FloatField()
    lng = models.FloatField()
    recorded_at = models.DateTimeField()
    received_at = models.DateTimeField()

    class Meta:
        indexes = [
            models.Index(
                fields=["vehicle", "-received_at"], name="reading_vehicle_receipt"
            )
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(lat__range=(-90, 90)), name="reading_lat_range"
            ),
            models.CheckConstraint(
                condition=models.Q(lng__range=(-180, 180)), name="reading_lng_range"
            ),
        ]
