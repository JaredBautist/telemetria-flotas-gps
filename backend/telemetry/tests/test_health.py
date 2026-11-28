from unittest.mock import patch

from django.db import OperationalError
from django.test import TestCase


class HealthTests(TestCase):
    def test_healthy_response_executes_a_database_query(self):
        with self.assertNumQueries(1):
            response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertEqual(response.json(), {"status": "ok"})

    def test_unreachable_database_returns_503(self):
        with patch(
            "telemetry.health.connection.cursor",
            side_effect=OperationalError("private"),
        ):
            response = self.client.get("/health")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"error": "Base de datos no disponible"})

    def test_unexpected_fault_is_logged_and_hidden_from_client(self):
        with (
            patch(
                "telemetry.health.connection.cursor",
                side_effect=RuntimeError("private"),
            ),
            self.assertLogs("telemetry.errors", level="ERROR") as captured,
        ):
            response = self.client.get("/health")

        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json(), {"error": "Error interno del servidor"})
        self.assertIn("RuntimeError: private", captured.output[0])

    def test_unsupported_method_is_localized_and_advertises_allowed_methods(self):
        response = self.client.post("/health", {}, content_type="application/json")

        self.assertEqual(response.status_code, 405)
        self.assertEqual(response.json(), {"error": "Método no permitido"})
        self.assertIn("GET", response["Allow"])

    def test_exact_route_has_no_trailing_slash_alias(self):
        self.assertEqual(self.client.get("/health/").status_code, 404)

    def test_browser_can_read_health_from_configured_origin(self):
        with self.settings(CORS_ALLOWED_ORIGINS=["http://localhost:3000"]):
            allowed = self.client.get("/health", HTTP_ORIGIN="http://localhost:3000")
            outsider = self.client.get("/health", HTTP_ORIGIN="http://localhost:4444")

        self.assertEqual(
            allowed["Access-Control-Allow-Origin"], "http://localhost:3000"
        )
        self.assertNotIn("Access-Control-Allow-Origin", outsider)
