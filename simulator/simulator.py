"""Send reproducible vehicle routes and intentionally malformed GPS reports."""

import argparse
import logging
import math
import signal
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from random import Random
from threading import Event
from urllib.parse import urlsplit

import requests

LAT_MIN, LAT_MAX = 4.60, 4.75
LNG_MIN, LNG_MAX = -74.20, -73.95
STEP = 0.0003
STATIONARY, INTERMITTENT = 3, 4
SILENCE_SECONDS = 150
BACKOFF_START, BACKOFF_LIMIT = 3, 30
HTTP_TIMEOUT = (2, 3)
FAULTS = (
    "campo ausente",
    "lat fuera de rango",
    "lng fuera de rango",
    "hora inválida",
    "ID vacío",
    "lat como texto",
)
logger = logging.getLogger("fleet")


@dataclass
class Location:
    lat: float
    lng: float
    heading: float

    def advance(self, rng: Random) -> None:
        """Turn slightly and reflect the step at the Bogotá bounding box."""
        self.heading += rng.uniform(-0.25, 0.25)
        lat = self.lat + STEP * math.sin(self.heading)
        lng = self.lng + STEP * math.cos(self.heading)
        if lat < LAT_MIN or lat > LAT_MAX:
            lat = 2 * (LAT_MIN if lat < LAT_MIN else LAT_MAX) - lat
            self.heading = -self.heading
        if lng < LNG_MIN or lng > LNG_MAX:
            lng = 2 * (LNG_MIN if lng < LNG_MIN else LNG_MAX) - lng
            self.heading = math.pi - self.heading
        self.lat, self.lng = lat, lng


def corrupt(report: dict[str, str | float], rng: Random, rate: float) -> str | None:
    """With the given probability, mutate one field and return the fault label."""
    if rng.random() >= rate:
        return None
    fault = rng.choice(FAULTS)
    match fault:
        case "campo ausente":
            del report[rng.choice(tuple(report))]
        case "lat fuera de rango":
            report["lat"] = 91
        case "lng fuera de rango":
            report["lng"] = -181
        case "hora inválida":
            report["timestamp"] = "hora inválida"
        case "ID vacío":
            report["vehicle_id"] = ""
        case "lat como texto":
            report["lat"] = str(report["lat"])
    return fault


@dataclass
class Totals:
    ok: int = 0
    expected: int = 0
    unexpected: int = 0

    @property
    def attempts(self) -> int:
        return self.ok + self.expected + self.unexpected


def response_message(response: requests.Response) -> str:
    """Extract an API diagnostic, including non-JSON gateway responses."""
    if response.status_code == 201:
        return "lectura recibida"
    try:
        body = response.json()
    except ValueError:
        return response.reason
    if isinstance(body, dict):
        return str(body.get("message") or body.get("error") or response.reason)
    return response.reason


def run_vehicle(
    number: int, endpoint: str, error_rate: float, rng: Random, stop: Event
) -> Totals:
    """Send until stopped. Each HTTP attempt receives exactly one outcome."""
    vehicle_id = f"VH-{number:03d}"
    location = Location(
        rng.uniform(LAT_MIN, LAT_MAX),
        rng.uniform(LNG_MIN, LNG_MAX),
        rng.uniform(0, math.tau),
    )
    totals = Totals()
    backoff = BACKOFF_START
    while not stop.is_set():
        report = {
            "vehicle_id": vehicle_id,
            "lat": round(location.lat, 6),
            "lng": round(location.lng, 6),
            "timestamp": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        }
        fault = corrupt(report, rng, error_rate)
        label = fault or "válido"
        try:
            response = requests.post(
                endpoint, json=report, timeout=HTTP_TIMEOUT, allow_redirects=False
            )
        except requests.RequestException as error:
            totals.unexpected += 1
            delay = backoff
            backoff = min(2 * backoff, BACKOFF_LIMIT)
            logger.warning(
                "[%s] %s | %s | reintento en %s s",
                vehicle_id,
                label,
                type(error).__name__,
                delay,
            )
        else:
            backoff = BACKOFF_START
            delay = rng.uniform(3, 5)
            if response.status_code == 201 and fault is None:
                totals.ok += 1
                if number == INTERMITTENT:
                    delay = SILENCE_SECONDS
            elif response.status_code == 400 and fault is not None:
                totals.expected += 1
            else:
                totals.unexpected += 1
            logger.info(
                "[%s] %s | HTTP %s | %s",
                vehicle_id,
                label,
                response.status_code,
                response_message(response),
            )
        if stop.wait(delay):
            break
        if number != STATIONARY:
            location.advance(rng)
    return totals


def main() -> None:
    """Run one independent worker per ID and reconcile results on shutdown."""
    parser = argparse.ArgumentParser(description="Simulador de flota GPS")
    parser.add_argument(
        "--api-url", default="http://localhost:8000", help="URL base del API"
    )
    parser.add_argument("--vehicles", type=int, default=5, help="cantidad de vehículos")
    parser.add_argument(
        "--error-rate", type=float, default=0.10, help="probabilidad entre 0 y 1"
    )
    parser.add_argument(
        "--seed", type=int, default=42, help="semilla de las rutas y los fallos"
    )
    args = parser.parse_args()
    if args.vehicles < 1:
        parser.error("--vehicles debe ser positivo")
    if not 0 <= args.error_rate <= 1:
        parser.error("--error-rate debe estar entre 0 y 1")
    url = urlsplit(args.api_url)
    if (
        url.scheme not in ("http", "https")
        or not url.hostname
        or url.query
        or url.fragment
    ):
        parser.error("--api-url debe ser una URL base HTTP o HTTPS")
    endpoint = args.api_url.rstrip("/") + "/gps"
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S"
    )
    stop = Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    with ThreadPoolExecutor(max_workers=args.vehicles) as pool:
        workers = [
            pool.submit(
                run_vehicle, n, endpoint, args.error_rate, Random(args.seed + n), stop
            )
            for n in range(1, args.vehicles + 1)
        ]
        totals = [worker.result() for worker in workers]
    print(
        f"Enviados: {sum(t.attempts for t in totals)} | OK: {sum(t.ok for t in totals)} | "
        f"Errores esperados: {sum(t.expected for t in totals)} | "
        f"Fallos inesperados: {sum(t.unexpected for t in totals)}",
        flush=True,
    )


if __name__ == "__main__":
    main()
