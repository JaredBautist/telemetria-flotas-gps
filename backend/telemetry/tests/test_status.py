import os
import runpy
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from django.core.exceptions import ImproperlyConfigured

from telemetry.status import compute_status


class StatusTests(TestCase):
    def test_first_report_and_transitions_during_silence(self):
        receipt = datetime(2026, 11, 27, tzinfo=UTC)
        for seconds, expected in [
            (0, "En movimiento"),
            (59, "En movimiento"),
            (60, "En movimiento"),
            (60.000001, "Detenido"),
            (61, "Detenido"),
            (119, "Detenido"),
            (120, "Detenido"),
            (120.000001, "Sin señal"),
            (121, "Sin señal"),
        ]:
            with self.subTest(seconds=seconds):
                now = receipt + timedelta(seconds=seconds)
                self.assertEqual(compute_status(receipt, receipt, now), expected)

    def test_fresh_contact_after_silence_preserves_old_movement(self):
        first = datetime(2026, 11, 27, tzinfo=UTC)
        now = first + timedelta(seconds=122)
        self.assertEqual(compute_status(now, first, now), "Detenido")
        self.assertEqual(compute_status(now, now, now), "En movimiento")

    def test_custom_windows_and_signal_loss_priority(self):
        receipt = datetime(2026, 11, 27, tzinfo=UTC)
        now = receipt + timedelta(seconds=4)
        for movement, silence, expected in [
            (3, 4, "Detenido"),
            (4, 4, "En movimiento"),
            (4, 3, "Sin señal"),
        ]:
            with self.subTest(movement=movement, silence=silence):
                self.assertEqual(
                    compute_status(
                        receipt,
                        receipt,
                        now,
                        moving_window_seconds=movement,
                        no_signal_seconds=silence,
                    ),
                    expected,
                )


class StatusSettingsTests(TestCase):
    def load_settings(self, **windows):
        environment = {"DB_ENGINE": "sqlite", "SECRET_KEY": "test-only", **windows}
        with patch.dict(os.environ, environment, clear=True):
            return runpy.run_path(str(Path(__file__).parents[2] / "config/settings.py"))

    def test_window_defaults_and_environment_overrides(self):
        for windows, expected in [
            ({}, (60, 120)),
            ({"MOVING_WINDOW_SECONDS": "3", "NO_SIGNAL_SECONDS": "8"}, (3, 8)),
        ]:
            with self.subTest(windows=windows):
                settings = self.load_settings(**windows)
                self.assertEqual(
                    (settings["MOVING_WINDOW_SECONDS"], settings["NO_SIGNAL_SECONDS"]),
                    expected,
                )

    def test_invalid_windows_fail_at_startup_with_setting_name(self):
        for name in ("MOVING_WINDOW_SECONDS", "NO_SIGNAL_SECONDS"):
            for value in ("", "3.5", "0", "-1"):
                with self.subTest(name=name, value=value):
                    with self.assertRaisesRegex(ImproperlyConfigured, name):
                        self.load_settings(**{name: value})
