from django.urls import path

from telemetry.health import health

handler404 = "telemetry.errors.route_not_found"

urlpatterns = [
    path("health", health, name="health"),
]
