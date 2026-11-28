from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from unittest import skipUnless
from unittest.mock import patch

from django.db import (
    IntegrityError,
    OperationalError,
    connection,
    connections,
    transaction,
)
from django.test import TestCase, TransactionTestCase

from telemetry.models import GpsReading, Vehicle
from telemetry.repository import record_reading

DEVICE_TIME = datetime(2026, 1, 5, 15, 20, tzinfo=UTC)
RECEIPT_TIME = DEVICE_TIME + timedelta(seconds=90)


def record(vehicle_id="VH-001", lat=4.7, lng=-74.0, timestamp=DEVICE_TIME):
    return record_reading(vehicle_id=vehicle_id, lat=lat, lng=lng, timestamp=timestamp)


class RepositoryTests(TestCase):
    def test_first_receipt_initializes_clocks_and_history(self):
        with patch("telemetry.repository.timezone.now", return_value=RECEIPT_TIME):
            reading = record()
        vehicle = Vehicle.objects.get()
        self.assertEqual(vehicle.pk, "VH-001")
        self.assertEqual(vehicle.last_seen, RECEIPT_TIME)
        self.assertEqual(vehicle.created_at, RECEIPT_TIME)
        self.assertEqual(vehicle.last_moved_at, RECEIPT_TIME)
        self.assertEqual(vehicle.last_reported_at, DEVICE_TIME)
        self.assertEqual((vehicle.last_lat, vehicle.last_lng), (4.7, -74.0))
        self.assertEqual(GpsReading.objects.get(pk=reading.pk).vehicle_id, vehicle.pk)
        self.assertEqual(
            (reading.recorded_at, reading.received_at), (DEVICE_TIME, RECEIPT_TIME)
        )

    def test_position_precision_and_delayed_device_time(self):
        times = [RECEIPT_TIME + timedelta(seconds=i) for i in range(5)]
        older_device_time = DEVICE_TIME - timedelta(days=1)
        with patch("telemetry.repository.timezone.now", side_effect=times):
            record()
            record()  # Duplicate transmissions still append history.
            record(lat=4.7000004, timestamp=older_device_time)
            vehicle = Vehicle.objects.get()
            self.assertEqual(vehicle.last_lat, 4.7000004)
            self.assertEqual(vehicle.last_moved_at, times[0])
            self.assertEqual(vehicle.last_seen, times[2])
            self.assertEqual(vehicle.last_reported_at, older_device_time)
            record(lat=4.7000006)
            vehicle.refresh_from_db()
            self.assertEqual(vehicle.last_moved_at, times[3])
            record(lat=4.7000006, lng=-74.0000006)
            vehicle.refresh_from_db()
            self.assertEqual(vehicle.last_moved_at, times[4])
            self.assertEqual(vehicle.created_at, times[0])
        self.assertEqual(GpsReading.objects.count(), len(times))

    def test_invalid_history_insert_rolls_back_creation_and_update(self):
        record("existing")
        original = Vehicle.objects.values().get()
        with patch.object(
            GpsReading.objects, "create", side_effect=IntegrityError("insert failed")
        ):
            for vehicle_id in ("existing", "new"):
                with (
                    self.subTest(vehicle_id=vehicle_id),
                    self.assertRaises(IntegrityError),
                ):
                    record(vehicle_id, lat=2)
        self.assertEqual(list(Vehicle.objects.values()), [original])
        self.assertEqual(GpsReading.objects.count(), 1)

    def test_exact_id_identity(self):
        identifiers = ["car", "CAR", "cár", "ca\u0301r"]
        for vehicle_id in identifiers:
            record(vehicle_id)
        self.assertEqual(
            set(Vehicle.objects.values_list("pk", flat=True)), set(identifiers)
        )

    def test_database_enforces_coordinate_constraints(self):
        reading = record()
        for model, key, updates in [
            (Vehicle, "VH-001", {"last_lat": -91}),
            (Vehicle, "VH-001", {"last_lng": 181}),
            (GpsReading, reading.pk, {"lat": 91}),
            (GpsReading, reading.pk, {"lng": -181}),
        ]:
            with (
                self.subTest(updates=updates),
                self.assertRaises(IntegrityError),
                transaction.atomic(),
            ):
                model.objects.filter(pk=key).update(**updates)

    def test_single_mysql_deadlock_retries_the_entire_write(self):
        real_insert = GpsReading.objects.create
        attempts = 0

        def fail_once(**fields):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise OperationalError(1213, "Deadlock found")
            return real_insert(**fields)

        with patch.object(GpsReading.objects, "create", side_effect=fail_once):
            record()
        self.assertEqual(attempts, 2)
        self.assertEqual(Vehicle.objects.count(), 1)
        self.assertEqual(GpsReading.objects.count(), 1)

    def test_persistent_deadlock_is_bounded(self):
        with (
            patch.object(
                GpsReading.objects,
                "create",
                side_effect=OperationalError(1213, "Deadlock"),
            ) as insert,
            self.assertRaises(OperationalError),
        ):
            record()
        self.assertEqual(insert.call_count, 3)
        self.assertFalse(Vehicle.objects.exists())

    def test_other_database_errors_propagate_without_retry(self):
        with (
            patch.object(
                GpsReading.objects,
                "create",
                side_effect=OperationalError(2013, "Lost connection"),
            ) as insert,
            self.assertRaises(OperationalError),
        ):
            record()
        self.assertEqual(insert.call_count, 1)
        self.assertFalse(Vehicle.objects.exists())


@skipUnless(connection.vendor == "mysql", "Requires real InnoDB row locks")
class ConcurrentIngestionTests(TransactionTestCase):
    def run_overlapping_writes(self, *, existing):
        if existing:
            record()
        barrier = Barrier(2, timeout=10)

        def submit(latitude):
            first_lock = True

            def overlap_lock(execute, sql, params, many, context):
                nonlocal first_lock
                if not first_lock or "FOR UPDATE" not in sql.upper():
                    return execute(sql, params, many, context)
                first_lock = False
                if existing:
                    barrier.wait()
                result = execute(sql, params, many, context)
                if not existing:
                    # Both transactions have seen the missing row before either inserts.
                    barrier.wait()
                return result

            try:
                with connection.execute_wrapper(overlap_lock):
                    return record(
                        lat=latitude, timestamp=DEVICE_TIME - timedelta(hours=latitude)
                    ).pk
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            ids = list(executor.map(submit, (5, 6)))
        self.assertEqual(len(set(ids)), 2)
        self.assertEqual(GpsReading.objects.count(), 2 + int(existing))
        vehicle = Vehicle.objects.get()
        history = list(GpsReading.objects.order_by("pk"))
        latest = history[-1]
        self.assertLessEqual(history[-2].received_at, latest.received_at)
        self.assertEqual((vehicle.last_lat, vehicle.last_lng), (latest.lat, latest.lng))
        self.assertEqual(vehicle.last_seen, latest.received_at)
        self.assertEqual(vehicle.last_moved_at, latest.received_at)
        self.assertEqual(vehicle.last_reported_at, latest.recorded_at)

    def test_simultaneous_first_reports(self):
        self.run_overlapping_writes(existing=False)

    def test_simultaneous_updates(self):
        self.run_overlapping_writes(existing=True)
