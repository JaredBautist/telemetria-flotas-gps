from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from django.test import TestCase, override_settings

from telemetry.models import GpsReading


class VehicleApiTests(TestCase):
    receipt = datetime(2026, 11, 27, 14, 15, 16, 123456, tzinfo=UTC)

    def report(self, vehicle_id, *, at=None, lat=4.65):
        with patch("django.utils.timezone.now", return_value=at or self.receipt):
            response = self.client.post(
                "/gps",
                {
                    "vehicle_id": vehicle_id,
                    "lat": lat,
                    "lng": -74.05,
                    "timestamp": "2000-01-01T00:00:00Z",
                },
                content_type="application/json",
            )
        self.assertEqual(response.status_code, 201, response.content)

    def assert_missing(self, response):
        self.assertEqual(response.status_code, 404, response.content)
        self.assertEqual(response.json(), {"error": "Vehículo no encontrado"})

    def test_empty_fleet_and_absent_vehicle(self):
        response = self.client.get("/vehicles")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])
        self.assert_missing(self.client.get("/vehicles/VH-404"))
        self.assert_missing(self.client.delete("/vehicles/VH-404"))

    def test_list_and_detail_share_exact_fields_and_case_sensitive_order(self):
        for vehicle_id in ["van", "Van", "VAN"]:
            self.report(vehicle_id)
        with patch("django.utils.timezone.now", return_value=self.receipt):
            fleet = self.client.get("/vehicles")
            self.assertEqual(fleet.status_code, 200)
            snapshots = fleet.json()
            self.assertEqual(
                [v["vehicle_id"] for v in snapshots], ["VAN", "Van", "van"]
            )
            for snapshot in snapshots:
                vehicle_id = snapshot["vehicle_id"]
                with self.subTest(vehicle_id=vehicle_id):
                    detail = self.client.get(f"/vehicles/{vehicle_id}")
                    self.assertEqual(detail.status_code, 200)
                    self.assertEqual(detail.json(), snapshot)
                    self.assertEqual(
                        snapshot,
                        {
                            "vehicle_id": vehicle_id,
                            "last_lat": 4.65,
                            "last_lng": -74.05,
                            "last_seen": "2026-11-27T14:15:16.123456Z",
                            "status": "En movimiento",
                        },
                    )

    def test_fleet_uses_one_query_and_one_clock_sample_as_it_grows(self):
        for size in (1, 16):
            for index in range(size):
                self.report(f"VH-{index:03}")
            with (
                self.subTest(size=size),
                patch(
                    "django.utils.timezone.now",
                    return_value=self.receipt + timedelta(seconds=60),
                ) as clock,
                self.assertNumQueries(1),
            ):
                snapshots = self.client.get("/vehicles").json()
                self.assertEqual(len(snapshots), size)
                self.assertEqual({v["status"] for v in snapshots}, {"En movimiento"})
                clock.assert_called_once_with()

    @override_settings(MOVING_WINDOW_SECONDS=2, NO_SIGNAL_SECONDS=5)
    def test_silence_then_unchanged_report_uses_server_clocks_and_configured_windows(
        self,
    ):
        self.report("clock")
        for age, expected in [(2, "En movimiento"), (5, "Detenido"), (6, "Sin señal")]:
            with (
                self.subTest(age=age),
                patch(
                    "django.utils.timezone.now",
                    return_value=self.receipt + timedelta(seconds=age),
                ),
            ):
                self.assertEqual(
                    self.client.get("/vehicles/clock").json()["status"], expected
                )
        later = self.receipt + timedelta(seconds=7)
        self.report("clock", at=later)
        with patch("django.utils.timezone.now", return_value=later):
            self.assertEqual(
                self.client.get("/vehicles/clock").json()["status"], "Detenido"
            )

    def test_canonical_paths_identify_original_id_for_read_and_delete(self):
        fixtures = [
            ("VH-001", "VH-001"),
            ("A/B", "~QS9C"),
            (".", "~Lg"),
            ("..", "~Li4"),
            ("~", "~fg"),
            ("stream", "~c3RyZWFt"),
            ("~QS9C", "~flFTOUM"),
            ("🚚 #?%", "~8J-amiAjPyU"),
        ]
        for vehicle_id, _ in fixtures:
            self.report(vehicle_id)
        for vehicle_id, segment in fixtures:
            path = f"/vehicles/{segment}"
            with self.subTest(vehicle_id=vehicle_id):
                detail = self.client.get(path)
                self.assertEqual(detail.status_code, 200)
                self.assertEqual(detail.json()["vehicle_id"], vehicle_id)
                deleted = self.client.delete(path)
                self.assertEqual(deleted.status_code, 204)
                self.assertEqual(deleted.content, b"")
                self.assert_missing(self.client.get(path))

    def test_invalid_segments_cannot_read_or_delete_an_existing_vehicle(self):
        for vehicle_id in ("V", "stream", "Á", "~", ".", ".."):
            self.report(vehicle_id)
        for segment in [
            "~",
            "~A",
            "~_w",
            "~+g",
            "~fg==",
            "~fh",
            "~Vg",
            "~IEE",
            "stream",
            ".",
            "..",
            "Á",
        ]:
            with self.subTest(segment=segment):
                self.assert_missing(self.client.get(f"/vehicles/{segment}"))
                self.assert_missing(self.client.delete(f"/vehicles/{segment}"))
        self.assertEqual(len(self.client.get("/vehicles").json()), 6)

    def test_delete_cascades_preserves_other_vehicle_and_allows_recreation(self):
        for vehicle_id in ["A", "a", "A"]:
            self.report(vehicle_id)
        deleted = self.client.delete("/vehicles/A")
        self.assertEqual(deleted.status_code, 204)
        self.assertEqual(deleted.content, b"")
        self.assert_missing(self.client.delete("/vehicles/A"))
        self.assertEqual(
            list(GpsReading.objects.values_list("vehicle_id", flat=True)), ["a"]
        )
        self.assertEqual(self.client.get("/vehicles/a").status_code, 200)
        self.report("A", lat=8)
        self.assertEqual(self.client.get("/vehicles/A").json()["last_lat"], 8)
        self.assertEqual(GpsReading.objects.filter(vehicle_id="A").count(), 1)

    def test_unsupported_methods_use_the_spanish_envelope(self):
        for path in ["/vehicles", "/vehicles/A"]:
            with self.subTest(path=path):
                response = self.client.put(path)
                self.assertEqual(response.status_code, 405)
                self.assertEqual(response.json(), {"error": "Método no permitido"})
