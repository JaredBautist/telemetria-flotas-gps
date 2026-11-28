import asyncio
import json
import time
from collections.abc import AsyncIterator

from asgiref.sync import sync_to_async
from django.http import HttpRequest, HttpResponse, JsonResponse, StreamingHttpResponse

from .serializers import SnapshotSerializer
from .snapshots import current_snapshots

SNAPSHOT_INTERVAL_SECONDS = 3
CHANGE_CHECK_SECONDS = 0.25

# shortcut: an in-process counter only reaches streams served by this same API process.
# Several workers or hosts would need a shared channel such as Redis pub/sub.
_change_count = 0


def notify_change() -> None:
    """Call after a committed write so open streams send a fresh snapshot early."""
    global _change_count
    _change_count += 1


def _fleet_json() -> str:
    return json.dumps(
        SnapshotSerializer(current_snapshots(), many=True).data,
        ensure_ascii=False,
        separators=(",", ":"),
    )


async def _events() -> AsyncIterator[str]:
    """Send the fleet now, after each committed change, and at least every few seconds."""
    while True:
        seen = _change_count
        fleet = await sync_to_async(_fleet_json)()
        yield f"event: snapshot\ndata: {fleet}\n\n"
        deadline = time.monotonic() + SNAPSHOT_INTERVAL_SECONDS
        # The timed snapshot also keeps proxies from closing an idle connection and lets
        # "Sin señal" appear while nobody reports. Django cancels this loop on disconnect.
        while _change_count == seen and time.monotonic() < deadline:
            await asyncio.sleep(CHANGE_CHECK_SECONDS)


async def vehicle_stream(request: HttpRequest) -> HttpResponse:
    """Server-Sent Events feed of the same snapshots as GET /vehicles."""
    if request.method != "GET":
        response = JsonResponse({"error": "Método no permitido"}, status=405)
        response["Allow"] = "GET"
        return response
    return StreamingHttpResponse(
        _events(),
        content_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
