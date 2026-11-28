import unittest
from random import Random
from unittest.mock import Mock, patch

import requests
from simulator import Location, corrupt, run_vehicle


class SimulatorTests(unittest.TestCase):
    def test_walk_is_bounded_and_small_even_at_a_corner(self):
        rng = Random(714)
        position = Location(4.75, -74.2, 2.3)
        for _ in range(10000):
            old = position.lat, position.lng
            position.advance(rng)
            self.assertTrue(4.60 <= position.lat <= 4.75)
            self.assertTrue(-74.20 <= position.lng <= -73.95)
            distance = sum(
                (a - b) ** 2 for a, b in zip(old, (position.lat, position.lng))
            )
            self.assertTrue(0 < distance < 0.00031**2)

    def test_fault_probabilities_and_coverage(self):
        rng = Random(71)
        sample = dict(
            vehicle_id="VH-001", lat=4.66, lng=-74.1, timestamp="2026-10-01T00:00:00Z"
        )
        self.assertIsNone(corrupt(sample.copy(), rng, 0))
        faults = set()
        injected = 0
        for _ in range(10000):
            report = sample.copy()
            fault = corrupt(report, rng, 0.1)
            if fault:
                faults.add(fault)
                injected += 1
                self.assertNotEqual(report, sample)
        self.assertEqual(len(faults), 6)
        self.assertTrue(900 <= injected <= 1100)
        self.assertIsNotNone(corrupt(sample.copy(), rng, 1))

    def simulate(self, number, results, error_rate=0):
        stop = Mock()
        stop.is_set.return_value = False
        stop.wait.side_effect = [False] * (len(results) - 1) + [True]
        responses = []
        for status in results:
            if isinstance(status, Exception):
                responses.append(status)
            else:
                response = Mock(status_code=status, reason="respuesta")
                response.json.return_value = {"message": "mensaje del API"}
                responses.append(response)
        with patch("simulator.requests.post", side_effect=responses) as post:
            totals = run_vehicle(
                number, "http://localhost/gps", error_rate, Random(43), stop
            )
        return (
            totals,
            [c.args[0] for c in stop.wait.call_args_list],
            [c.kwargs for c in post.call_args_list],
        )

    def test_quiet_vehicle_starts_silence_only_after_success_and_moves_on_return(self):
        totals, waits, posts = self.simulate(4, [503, 201, 201])
        self.assertEqual(waits[1:], [150, 150])
        self.assertLess(waits[0], 150)
        self.assertNotEqual(posts[1]["json"]["lat"], posts[2]["json"]["lat"])
        self.assertEqual((totals.ok, totals.unexpected), (2, 1))

    def test_stationary_vehicle_and_fresh_samples_after_network_error(self):
        failures = [requests.ConnectionError()] * 8
        totals, waits, posts = self.simulate(
            3, [*failures, 201, requests.Timeout(), 201]
        )
        self.assertEqual(waits[:8], [3, 6, 12, 24, 30, 30, 30, 30])
        self.assertEqual(waits[-2], 3)
        self.assertTrue(3 <= waits[-1] <= 5)
        self.assertEqual(len({p["json"]["lat"] for p in posts}), 1)
        self.assertTrue(all(p["timeout"] for p in posts))
        self.assertTrue(all(p["json"]["timestamp"].endswith("Z") for p in posts))
        self.assertIsNot(posts[0]["json"], posts[1]["json"])
        self.assertEqual(totals.attempts, 11)

    def test_only_actual_invalid_400_counts_as_expected(self):
        totals, _, _ = self.simulate(1, [400, 201, 500], 1)
        self.assertEqual((totals.ok, totals.expected, totals.unexpected), (0, 1, 2))
        totals, _, _ = self.simulate(1, [400, 200], 0)
        self.assertEqual(totals.unexpected, 2)
