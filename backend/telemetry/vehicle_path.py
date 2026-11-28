import base64
import binascii
import re

from rest_framework.exceptions import NotFound

from .serializers import MAX_VEHICLE_ID_LENGTH

LITERAL_SEGMENT = re.compile(r"[a-zA-Z0-9_.-]+")
RESERVED_SEGMENTS = {".", "..", "stream"}
# One Unicode code point needs at most four UTF-8 bytes, each base64 digit holds six bits.
MAX_ENCODED_LENGTH = (MAX_VEHICLE_ID_LENGTH * 4 * 8 + 5) // 6


def _is_literal(vehicle_id: str) -> bool:
    return (
        bool(LITERAL_SEGMENT.fullmatch(vehicle_id))
        and vehicle_id not in RESERVED_SEGMENTS
    )


def decode_vehicle_id(segment: str) -> str:
    """Resolve a canonical URL segment to its exact stored ID, or raise HTTP 404."""
    if not segment.startswith("~"):
        if len(segment) <= MAX_VEHICLE_ID_LENGTH and _is_literal(segment):
            return segment
        raise NotFound()

    encoded = segment[1:]
    if len(encoded) > MAX_ENCODED_LENGTH:
        raise NotFound()
    try:
        raw = base64.b64decode(
            encoded + "=" * (-len(encoded) % 4), altchars=b"-_", validate=True
        )
        vehicle_id = raw.decode("utf-8")
    except (ValueError, binascii.Error) as exc:
        raise NotFound() from exc

    if (
        not 1 <= len(vehicle_id) <= MAX_VEHICLE_ID_LENGTH
        or vehicle_id != vehicle_id.strip()
        or _is_literal(vehicle_id)
        or base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=") != encoded
    ):
        raise NotFound()
    return vehicle_id
