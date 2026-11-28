import asyncio
import json
from unittest.mock import patch

from django.test import TestCase

from telemetry import stream


def parse(chunk: bytes) -> tuple[str, list]:
    lines = chunk.decode().strip().split("\n")
    event = lines[0].removeprefix("event: ")
    return event, json.loads(lines[1].removeprefix("data: "))


class SnapshotStreamTests(TestCase):
    def report(self, vehicle_id: str) -> None:
        response = self.client.post(
            "/gps",
            {
                "vehicle_id": vehicle_id,
                "lat": 4.65,
                "lng": -74.05,
                "timestamp": "2026-11-28T10:00:00Z",
            },
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201, response.content)

    async def test_first_event_is_the_current_fleet(self):
        await self.async_report("VH-001")
        response = await self.async_client.get("/vehicles/stream")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/event-stream")
        self.assertEqual(response["Cache-Control"], "no-cache")
        events = aiter(response.streaming_content)
        event, fleet = parse(await anext(events))
        self.assertEqual(event, "snapshot")
        self.assertEqual([v["vehicle_id"] for v in fleet], ["VH-001"])
        self.assertEqual(
            set(fleet[0]), {"vehicle_id", "last_lat", "last_lng", "last_seen", "status"}
        )
        await events.aclose()

    async def async_report(self, vehicle_id: str) -> None:
        response = await self.async_client.post(
            "/gps",
            {
                "vehicle_id": vehicle_id,
                "lat": 4.65,
                "lng": -74.05,
                "timestamp": "2026-11-28T10:00:00Z",
            },
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201, response.content)

    async def test_a_committed_change_is_sent_before_the_timed_snapshot(self):
        with (
            patch.object(stream, "SNAPSHOT_INTERVAL_SECONDS", 60),
            patch.object(stream, "CHANGE_CHECK_SECONDS", 0.01),
        ):
            response = await self.async_client.get("/vehicles/stream")
            events = aiter(response.streaming_content)
            _, fleet = parse(await anext(events))
            self.assertEqual(fleet, [])
            await self.async_report("VH-002")
            _, fleet = parse(await asyncio.wait_for(anext(events), timeout=2))
            self.assertEqual([v["vehicle_id"] for v in fleet], ["VH-002"])
            await self.async_client.delete("/vehicles/VH-002")
            _, fleet = parse(await asyncio.wait_for(anext(events), timeout=2))
            self.assertEqual(fleet, [])
            await events.aclose()

    async def test_silence_still_produces_timed_snapshots(self):
        with (
            patch.object(stream, "SNAPSHOT_INTERVAL_SECONDS", 0.05),
            patch.object(stream, "CHANGE_CHECK_SECONDS", 0.01),
        ):
            response = await self.async_client.get("/vehicles/stream")
            events = aiter(response.streaming_content)
            await anext(events)
            event, _ = parse(await asyncio.wait_for(anext(events), timeout=2))
            self.assertEqual(event, "snapshot")
            await events.aclose()

    def test_stream_is_not_mistaken_for_a_vehicle_id(self):
        self.report("VH-003")
        self.report("stream")
        for method in (self.client.post, self.client.delete):
            response = method("/vehicles/stream")
            self.assertEqual(response.status_code, 405)
            self.assertEqual(response.json(), {"error": "Método no permitido"})
        self.assertEqual(
            self.client.get("/vehicles/~c3RyZWFt").json()["vehicle_id"], "stream"
        )
        self.assertEqual(len(self.client.get("/vehicles").json()), 2)
