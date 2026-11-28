from django.urls import path

from telemetry.health import health
from telemetry.views import gps, vehicle_detail, vehicles

handler404 = "telemetry.errors.route_not_found"

urlpatterns = [
    path("health", health, name="health"),
    path("gps", gps, name="gps"),
    path("vehicles", vehicles, name="vehicles"),
    path("vehicles/<str:segment>", vehicle_detail, name="vehicle-detail"),
]
