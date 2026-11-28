from django.urls import path

from telemetry.health import health
from telemetry.views import gps

handler404 = "telemetry.errors.route_not_found"

urlpatterns = [
    path("health", health, name="health"),
    path("gps", gps, name="gps"),
]
