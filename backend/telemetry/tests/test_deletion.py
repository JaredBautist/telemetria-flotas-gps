from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Event
from unittest import skipUnless
from unittest.mock import patch

from django.db import IntegrityError, connection, connections
from django.test import TestCase, TransactionTestCase

from telemetry import repository
from telemetry.models import GpsReading, Vehicle

DEVICE_TIME = datetime(2026, 1, 5, 15, 20, tzinfo=UTC)


def record(vehicle_id="car", lat=1):
    return repository.record_reading(
        vehicle_id=vehicle_id, lat=lat, lng=0, timestamp=DEVICE_TIME
    )


class DeletionTests(TestCase):
    def test_delete_preserves_other_vehicle_and_its_history(self):
        record()
        record(lat=2)
        other = record("CAR")
        self.assertTrue(repository.delete_vehicle("car"))
        self.assertFalse(repository.delete_vehicle("car"))
        self.assertEqual(list(Vehicle.objects.values_list("pk", flat=True)), ["CAR"])
        self.assertEqual(
            list(GpsReading.objects.values_list("pk", flat=True)), [other.pk]
        )

    def test_first_report_recovers_if_duplicate_insert_winner_was_deleted(self):
        create_vehicle = Vehicle.objects.create
        duplicate = IntegrityError(1062, "Duplicate entry")

        def insert_after_delete(**fields):
            # The competing row has disappeared by the time we reacquire its lock.
            if insert.call_count == 1:
                raise duplicate
            return create_vehicle(**fields)

        with patch.object(
            Vehicle.objects, "create", side_effect=insert_after_delete
        ) as insert:
            result = record()
        self.assertEqual(GpsReading.objects.get().pk, result.pk)
        self.assertEqual(Vehicle.objects.get().pk, "car")


@skipUnless(connection.vendor == "mysql", "Requires real InnoDB row locks")
class ConcurrentDeletionTests(TransactionTestCase):
    def run_in_lock_order(self, first, second):
        first_has_lock = Event()
        second_requests_lock = Event()

        def run(action, leads):
            def synchronize(execute, sql, params, many, context):
                if "FOR UPDATE" not in sql.upper():
                    return execute(sql, params, many, context)
                if leads:
                    result = execute(sql, params, many, context)
                    first_has_lock.set()
                    self.assertTrue(second_requests_lock.wait(10))
                    return result
                second_requests_lock.set()
                return execute(sql, params, many, context)

            try:
                with connection.execute_wrapper(synchronize):
                    return action()
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            leader = executor.submit(run, first, True)
            self.assertTrue(first_has_lock.wait(10))
            follower = executor.submit(run, second, False)
            return leader.result(), follower.result()

    def test_report_before_delete_removes_both_readings(self):
        record()
        _, deleted = self.run_in_lock_order(
            lambda: record(lat=2), lambda: repository.delete_vehicle("car")
        )
        self.assertTrue(deleted)
        self.assertFalse(Vehicle.objects.exists())
        self.assertFalse(GpsReading.objects.exists())

    def test_delete_before_report_starts_new_history_and_clocks(self):
        record()
        deleted, new_reading = self.run_in_lock_order(
            lambda: repository.delete_vehicle("car"), lambda: record(lat=2)
        )
        self.assertTrue(deleted)
        self.assertEqual(GpsReading.objects.get().pk, new_reading.pk)
        fresh = Vehicle.objects.get()
        self.assertEqual(fresh.created_at, new_reading.received_at)
        self.assertEqual(fresh.last_moved_at, new_reading.received_at)
        self.assertEqual(fresh.last_lat, 2)
