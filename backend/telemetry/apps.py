from django.apps import AppConfig
from django.db.backends.signals import connection_created


def register_test_collation(sender, connection, **kwargs):
    """Give SQLite tests MySQL's exact Unicode code-point ordering."""
    if connection.vendor == "sqlite":
        connection.connection.create_collation(
            "utf8mb4_0900_bin", lambda left, right: (left > right) - (left < right)
        )


class TelemetryConfig(AppConfig):
    name = "telemetry"

    def ready(self):
        connection_created.connect(register_test_collation)
