import json
from datetime import UTC, datetime

from django.test import TestCase

from telemetry.models import GpsReading, Vehicle


class GpsIngestionTests(TestCase):
    sample = {
        "vehicle_id": " VH-001 ",
        "lat": 4.65,
        "lng": -74.05,
        "timestamp": "2026-11-27T11:30:00.123456-05:00",
    }

    def post(self, payload):
        return self.client.post(
            "/gps", json.dumps(payload), content_type="application/json"
        )

    def assert_invalid(self, response, *fields):
        self.assertEqual(response.status_code, 400, response.content)
        error = response.json()
        self.assertEqual(error["error"], "Datos inválidos")
        self.assertEqual(set(error["fields"]), set(fields))
        self.assertEqual(error["message"], next(iter(error["fields"].values())))
        for message in error["fields"].values():
            self.assertIsInstance(message, str)
            self.assertTrue(message.strip())

    def test_post_returns_the_committed_reading_and_distinct_server_time(self):
        response = self.post({**self.sample, "extra": "ignored"})
        self.assertEqual(response.status_code, 201, response.content)
        reading = GpsReading.objects.get()
        expected_recorded = datetime(2026, 11, 27, 16, 30, 0, 123456, tzinfo=UTC)
        self.assertEqual(reading.recorded_at, expected_recorded)
        self.assertNotEqual(reading.received_at, expected_recorded)
        self.assertEqual(
            response.json(),
            {
                "vehicle_id": "VH-001",
                "lat": 4.65,
                "lng": -74.05,
                "timestamp": "2026-11-27T16:30:00.123456Z",
                "received_at": reading.received_at.isoformat().replace("+00:00", "Z"),
            },
        )
        self.assertEqual(Vehicle.objects.get().last_seen, reading.received_at)

    def test_fraction_applies_to_the_least_precise_time_unit(self):
        for clock, expected_utc in [
            ("12.5Z", "12:30:00Z"),
            ("12:30.5Z", "12:30:30Z"),
            ("1230,125+0230", "10:00:07.500000Z"),
            ("12.000000001-05:00", "17:00:00.000003Z"),
            ("12.999999999999999999999999999999", "12:59:59.999999Z"),
            ("123045.12345678Z", "12:30:45.123456Z"),
        ]:
            with self.subTest(clock=clock):
                response = self.post(
                    {**self.sample, "timestamp": f"2026-11-27T{clock}"}
                )
                self.assertEqual(response.status_code, 201, response.content)
                self.assertEqual(
                    response.json()["timestamp"], f"2026-11-27T{expected_utc}"
                )

    def test_accepts_limits_zero_unicode_and_floating_point_coordinates(self):
        for lat, lng in [
            (-90, -180),
            (0, 0),
            (90, 180),
            (4.6500000123, -74.0123456789),
        ]:
            with self.subTest(lat=lat, lng=lng):
                response = self.post(
                    {
                        **self.sample,
                        "vehicle_id": " 🚚" + "A" * 63 + " ",
                        "lat": lat,
                        "lng": lng,
                        "timestamp": "2026-11-27T10:00",
                    }
                )
                self.assertEqual(response.status_code, 201, response.content)
                self.assertEqual(response.json()["timestamp"], "2026-11-27T10:00:00Z")
                self.assertEqual(response.json()["lat"], lat)
                self.assertEqual(response.json()["lng"], lng)
        self.assertEqual(GpsReading.objects.count(), 4)
        self.assertEqual(Vehicle.objects.count(), 1)

    def test_validates_all_fields_at_once_and_ignores_no_required_fields(self):
        for body in [
            {},
            {"vehicle_id": [], "lat": True, "lng": "0", "timestamp": None},
        ]:
            self.assert_invalid(
                self.post(body), "vehicle_id", "lat", "lng", "timestamp"
            )
        self.assertFalse(Vehicle.objects.exists())
        self.assertFalse(GpsReading.objects.exists())

    def test_missing_and_null_errors_name_each_field_in_the_summary(self):
        for field in self.sample:
            missing = self.sample.copy()
            del missing[field]
            for body, reason in [
                (missing, "es obligatorio"),
                ({**self.sample, field: None}, "no puede ser nulo"),
            ]:
                with self.subTest(field=field, reason=reason):
                    response = self.post(body)
                    self.assert_invalid(response, field)
                    self.assertEqual(
                        response.json()["message"], f"El campo '{field}' {reason}"
                    )

    def test_field_errors_do_not_change_existing_snapshot_or_history(self):
        self.assertEqual(self.post(self.sample).status_code, 201)
        original = Vehicle.objects.values().get()
        invalid = {
            "vehicle_id": [None, 12, False, "\t  ", "a" * 65, "V\udfff"],
            "lat": [None, True, "4.7", [], {}, 91, -90.0001, 10**400],
            "lng": [False, "0", 180.0001, -181],
            "timestamp": [
                None,
                0,
                {},
                "",
                "2026-11-27",
                "2026-02-30T00:00:00",
                "2026-11-27X01:00:00",
                "2026-11-27T12:00+02:65",
                "1000-01-01T00:00+01:00",
                "9999-12-31T23:59:59-01:00",
            ],
        }
        for field, values in invalid.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    response = self.post({**self.sample, "lat": 8, field: value})
                    self.assert_invalid(response, field)
        self.assertEqual(Vehicle.objects.values().get(), original)
        self.assertEqual(GpsReading.objects.count(), 1)

    def test_range_error_matches_public_contract(self):
        response = self.post({**self.sample, "lat": 91})
        self.assert_invalid(response, "lat")
        self.assertEqual(
            response.json()["message"], "El campo 'lat' debe estar entre -90 y 90"
        )

    def test_body_errors_and_out_of_range_json_exponent(self):
        for body in [
            "{",
            "[]",
            "null",
            '"gps"',
            "7",
            "",
            '{"lat": NaN}',
            '{"lng": Infinity}',
        ]:
            with self.subTest(body=body):
                self.assert_invalid(
                    self.client.post("/gps", body, content_type="application/json"),
                    "body",
                )
        huge = json.dumps(self.sample).replace("4.65", "1e999")
        self.assert_invalid(
            self.client.post("/gps", huge, content_type="application/json"), "lat"
        )
        self.assertFalse(Vehicle.objects.exists())
        self.assertFalse(GpsReading.objects.exists())

    def test_only_posted_json_is_accepted(self):
        self.assertEqual(self.client.get("/gps").status_code, 405)
        response = self.client.post("/gps", "hello", content_type="text/plain")
        self.assertEqual(response.status_code, 415)
        self.assertIsInstance(response.json()["error"], str)
