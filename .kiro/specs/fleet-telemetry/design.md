# Fleet telemetry design

**Approved functional baseline** · [Numbered acceptance criteria](requirements.md) · [Implementation and verification tasks](tasks.md).

## Repository and module boundaries

```text
./                         repository root containing the assessment PDF
  .kiro/specs/fleet-telemetry/  requirements.md, design.md, tasks.md
  backend/                 Django configuration and one telemetry feature
    telemetry/             domain rule, use cases, ORM repository, HTTP serializers/views, tests
  frontend/                Next.js App Router, strict TypeScript, Tailwind CSS
    app/                   route and layout
    components/fleet/      FleetMap, VehicleTable, StatusBadge, LastUpdated, ConnectionBanner
    hooks/                 useVehicles fetch lifecycle and mutations
    lib/                   api.ts HTTP adapter and types.ts wire types
  simulator/               independent Python CLI and its requirements
  docs/                    ai-log.md and GUIA-SUSTENTACION.md
  docker-compose.yml
  .env.example
  README.md
```

Each executable has its own dependencies. The simulator knows the HTTP contract only. The backend groups one bounded context around vehicle telemetry. A small Repository owns the transaction and ORM queries. Views translate HTTP, serializers validate transport types, and use cases invoke persistence and the pure state rule. ORM models describe storage. HTTP representations are mapped explicitly.

```mermaid
flowchart LR
    S[Python simulator] -->|POST /gps| A[Django REST API]
    A -->|transaction or snapshot query| DB[(MySQL 8)]
    W[Next.js operator panel] -->|GET vehicles / DELETE vehicle| A
    W -->|Liberty vector tiles| M[OpenFreeMap]
```

## Component contracts

| Component | Input → output | Verification boundary |
|---|---|---|
| HTTP serializer | Untrusted JSON → validated device report or localized field errors | Raw HTTP requests, including malformed JSON |
| Ingestion repository | Validated report → committed reading and vehicle snapshot clocks | MySQL transaction, concurrent create/update and rollback |
| Status rule | Last contact, last movement, server time → one of three literal labels | Table-driven tests using an injected clock |
| Fleet controller hook | Successful snapshot or transport failure → list, freshness and connection state | Controlled delays, unmount and stale responses |
| FleetMap | Current vehicle snapshots and selected ID → keyed markers and selection events | Real browser, tile failure, zoom and bidirectional selection |

## Ingestion sequence

```mermaid
sequenceDiagram
    participant Device
    participant API
    participant DB as MySQL
    Device->>API: POST /gps
    alt Invalid body or field
        API-->>Device: 400 with field diagnostics
    else Valid report
        API->>DB: Begin transaction and lock or create vehicle
        API->>DB: Update clocks and append reading
        alt Both writes succeed
            API->>DB: Commit
            API-->>Device: 201 with stored reading
        else Write fails
            API->>DB: Roll back both changes
            API-->>Device: Localized error if retry cannot succeed
        end
    end
```

## HTTP contract

Declare exact routes with `APPEND_SLASH=False`. Transport is JSON except for 204 and optional SSE. Response dates use ISO 8601 UTC with a final `Z`. Status code plus the stable top-level `error` string discriminates errors. Consumers use field keys to associate diagnostics with inputs.

| Method and path | Success body | Expected errors |
|---|---|---|
| POST `/gps` | 201 · Reading | 400 invalid JSON/fields, 415 unsupported media type |
| GET `/vehicles` | 200 · array of Snapshot ordered by vehicle_id | Generic server error |
| GET `/vehicles/<vehicle_id>` | 200 · Snapshot | 404 missing |
| DELETE `/vehicles/<vehicle_id>` | 204 · empty body | 404 missing |
| GET `/health` | 200 · `{"status":"ok"}` when the API can query the database | 503 when unavailable |

| DTO | Required keys and types |
|---|---|
| GpsInput | `vehicle_id: string`, `lat: number`, `lng: number`, `timestamp: string` |
| Reading | `vehicle_id: string`, `lat: number`, `lng: number`, `timestamp: string` (normalized device time), `received_at: string` |
| Snapshot | Exactly `vehicle_id: string`, `last_lat: number`, `last_lng: number`, `last_seen: string` and `status` (one of “En movimiento”, “Detenido”, “Sin señal”). |

Ordinary IDs such as `VH-001` use their literal path segment. For an ID outside the ASCII set of letters, digits, underscore, hyphen and period, or equal to `.`, `..` or `stream`, the client uses a tilde followed by the unpadded base64url encoding of the UTF-8 ID. This includes IDs beginning with a literal tilde. For example, POST accepts `A/B`, and both GET and DELETE address it as `/vehicles/~QS9C`. Decode once at the HTTP boundary. An invalid encoded segment resolves to 404. JSON always carries the original trimmed ID. Test the same path fixtures in the client and API.

`serializers.Serializer` validates original JSON types before DRF conversions. Trim the ID and require 1–64 characters. Coordinates accept finite JSON numbers including zero, with inclusive ±90 latitude and ±180 longitude. Reject strings, booleans, nulls, NaN and infinities. Require an ISO 8601 date **and time** within the representable MySQL date range after UTC conversion. Accept offsets and Z, interpret a missing offset as UTC. A decimal applies to the smallest supplied time unit: for example, 12:30.5Z is 12:30:30Z. Retain microseconds at the storage boundary. Ignore additional object members. Invalid readings have zero database effects.

The DRF exception handler localizes errors. Every 400 has the following shape. For a malformed or non-object body use `fields.body`. For multiple bad fields return all detected errors and the first field message in `message`.

```json
{"error":"Datos inválidos","message":"El campo 'lat' debe estar entre -90 y 90","fields":{"lat":"El campo 'lat' debe estar entre -90 y 90"}}
```

Missing vehicle is exactly `{"error":"Vehículo no encontrado"}`. Unsupported method, unsupported media, service unavailable and unexpected failure use the same top-level key with a Spanish message and HTTP 405/415/503/500 respectively. Log unexpected faults server-side. Keep tracebacks and credentials out of responses.

## Storage and write order

| Entity | Fields and constraints |
|---|---|
| Vehicle | `vehicle_id` string(64) primary key with a binary utf8mb4 collation for exact identity and ordering, `last_lat`, `last_lng` doubles, `last_seen`, `last_reported_at`, `last_moved_at`, `created_at` UTC datetimes. All required. |
| GpsReading | Generated primary key, mandatory vehicle FK with cascade deletion, `lat`, `lng` doubles, `recorded_at` device time and `received_at` server time. Composite index `(vehicle, -received_at)`. |

1. Validate before opening a transaction. In `transaction.atomic()`, lock the matching vehicle with `select_for_update()`. For a missing row, attempt creation in a savepoint. On a competing primary-key insertion, roll back the savepoint and acquire the winner’s row lock. Use MySQL InnoDB with READ COMMITTED. Retry the whole transaction on a retryable deadlock with a bounded attempt count.
2. Sample a single UTC receipt time once the write has its turn. Initialize both clocks on creation. For an existing vehicle compare the previous and incoming position after rounding each component to six decimals. Preserve the full submitted coordinates in storage. Change `last_moved_at` only on movement. Always update `last_seen` and `last_reported_at`.
3. Insert the reading and commit both changes together. Device timestamps can go backwards. The latest accepted write determines the visible position. Identical valid submissions each record a transmission.
4. For a snapshot, read the vehicle columns in one query and sample one server time for the whole response. `compute_status(last_seen, last_moved_at, now)` is framework-free. Its configurable default thresholds are `MOVING_WINDOW_SECONDS=60` and `NO_SIGNAL_SECONDS=120`. Persist the clocks and compute the label on every read.
5. Delete in a transaction under the same per-vehicle lock. A write ordered before deletion is removed with its history. A write ordered after deletion creates a fresh vehicle. A separate vehicle and its history survive.

Use enforced coordinate check constraints in the initial migration. Review forward and reverse SQL against MySQL. Reversing initial table creation removes its data. Scope the reversal rehearsal to a disposable database. Store timestamps at microsecond precision. Reading history grows with each accepted transmission. Describe indexed, batched age-based retention as a future policy in the README.

## Operator panel

The first screen answers “¿Qué vehículo perdió señal y dónde fue su última transmisión?”. Use a compact “Monitoreo de flota” header, the age of the last successful fetch and three inline counts derived from the same snapshot as the markers. Case-sensitive IDs, aligned coordinates and local receipt times make list-to-map comparison practical.

On desktop the fleet list and the larger Bogotá map sit side by side. On mobile, show counts, compact vehicle cards and a full-width map in one column. Selecting “Ver en mapa” on a card brings its popup into view. A marker selects the corresponding item without stealing keyboard focus during polling. Use Barlow with tabular numerals, graphite surfaces and a clear light theme following system preference. Reserve green, amber and red for movement, stopped and signal loss. Pair each with a distinct icon and the literal status. Verify readable contrast, visible focus, keyboard-operable selection, touch targets and focus return from the confirmation dialog.

`useVehicles` owns one in-flight request, an AbortController and one chained timeout. On unmount cancel both. On confirmed delete, invalidate older fetch results and refresh. Treat a stale 404 as already absent, give feedback and reconcile. A fresh ingestion may legitimately bring the ID back. Only successful snapshots reset the “Última actualización” counter. Keep the local one-second tick inside LastUpdated.

Load FleetMap from a client component through `next/dynamic` with SSR disabled. Load Leaflet and MapLibre CSS, register the binding supported by the pinned release, and load the Liberty style. Use keyed circle markers with text-safe popup content. Fit bounds on the first **nonempty** snapshot only. Apply subsequent marker adds, moves and removals in place. Show OpenFreeMap, OpenMapTiles and OpenStreetMap attribution on mobile and desktop. If tiles or WebGL fail, keep the list usable and the map failure distinct from API connectivity. Verify the binding and worker in the Next.js production build. [OpenFreeMap integration guide](https://openfreemap.org/quick_start/) · [Leaflet binding](https://github.com/maplibre/maplibre-gl-leaflet)

## Simulator and runtime

Independent Python CLI with `requests`, one worker per vehicle and interruptible delays. Expose `--api-url`, `--vehicles`, `--error-rate` and `--seed`. Defaults are localhost:8000, five vehicles and probability 0.10. Use independent seeded random streams. Keep valid positions within latitude 4.60–4.75 and longitude −74.20 to −73.95. Active workers wait 3–5 s between attempts. VH-001/002/005 walk with a heading and small steps around 0.0003°. VH-003 repeats its initial position. VH-004 successfully reports before starting a 150 s silence, then resumes and repeats. Additional IDs use the moving profile.

Draw errors per attempted transmission. Vary missing fields, invalid latitude or longitude, bad time, blank ID and string latitude. Log vehicle, injected fault, status and response message. A rejected valid request, accepted invalid request or wrong status counts as unexpected. Apply request timeouts and bounded exponential backoff to connectivity failures. Generate a fresh sample after uncertain delivery. On interruption join workers and print attempts, successes, expected rejections and unexpected failures.

Compose runs MySQL 8 with a named volume and health check, Django/DRF on Python 3.12 with mysqlclient, Next.js standalone and the optional simulator profile. The API waits for DB readiness, migrates and starts. The simulator waits for API readiness. Use multi-stage backend/frontend images, scoped build contexts and dockerignore files. Backend build packages include `default-libmysqlclient-dev`, `build-essential` and `pkg-config`. Supply browser-accessible `NEXT_PUBLIC_API_URL` at web build time (default `http://localhost:8000`). The Compose simulator uses `http://api:8000`. Supply DEBUG, SECRET_KEY, ALLOWED_HOSTS, allowed CORS origins, DB connection values and state windows via environment. Local setup must provision dev-only secrets without committing usable credentials. Use MySQL by default. An explicit test-only DB_ENGINE switch enables SQLite for quick tests.

## Local startup contract

| Mode and prerequisites | Commands from the repository root |
|---|---|
| Compose · Docker Engine with Compose, POSIX shell and OpenSSL | 1. `./scripts/setup-local` 2. `docker compose up --build -d` 3. `docker compose --profile simulator up simulator` |
| Native · Python 3.12, pinned Node/npm toolchain, MySQL 8 running, mysqlclient build headers, pkg-config, compiler, POSIX shell, OpenSSL and a local MySQL account able to provision the demo DB/user | 1. `./scripts/setup-local --native` 2. `./scripts/run-local` (API and web) 3. In another terminal, `./scripts/run-simulator` |

Open localhost:3000 in the browser. The setup helper creates missing random dev credentials in a Git-ignored, owner-readable env file and preserves them on repeat runs. Native setup also provisions the dedicated database/user, installs pinned dependencies and applies migrations. Use the native administrator’s existing login mechanism for provisioning. Document prerequisites and the pinned runtime versions in the README. Both modes share the public API contract. Test entry point after Compose setup is `./scripts/test`.

## Decision records

| Decision and context | Chosen approach and consequence | Alternative considered and cost |
|---|---|---|
| ADR-01 · Current status changes during silence | Compute from receipt and movement clocks on read. The first sample counts as movement for 60 s. Server receipt keeps skewed device clocks from changing signal state. | Storing status requires a timer to expire idle rows. Device time conflates communication loss and clock skew. |
| ADR-02 · Preserve history and serve the live panel | MySQL history plus one locked snapshot per vehicle. A single list query serves position and clocks. Cost is an extra write per accepted report. | Scanning history on each poll increases work as the demo runs. An in-memory dictionary loses data at restart. |
| ADR-03 · Refresh with predictable failure behavior | Ship polling first. Consider SSE under ASGI/uvicorn only after the core passes. If added, send the same snapshots after committed ingests and about every 3 s, issue pings, clean up disconnected clients and revert to polling on failure. A single API process suffices for the demonstration. | WebSockets add a bidirectional protocol to a read-only stream. Redis or Channels would introduce unnecessary infrastructure. |
| ADR-04 · Deliver a usable geographic view | Leaflet manages interaction and markers. MapLibre renders the OpenFreeMap vector layer. Tile requests need network access and a working graphics context. | Static mock coordinates simplify setup but break the visible connection to the simulator. |
| ADR-05 · Keep the exercise explainable | One Django feature with explicit transport, service and persistence boundaries, one Next.js screen with local state. Operate as a local single-tenant demo on loopback. | Separate services, authentication, a global state store and rate limiting add work beyond the brief. Public hosting would require a separate access and traffic-control design. |

## Correctness properties and verification

| Property | Requirements | Representative check |
|---|---|---|
| An invalid request leaves the history and snapshot unchanged. A committed valid request adds exactly one reading. | 1.1–1.4 | Compare row counts and snapshot fields before and after HTTP requests, including rollback and concurrent first reports on MySQL. |
| Only server receipt and movement clocks influence status. | 2.1–2.6 | At t=0 a new vehicle is moving. With no further reports it is stopped at t=61 and t=120, and loses signal at t=121. An unchanged report at t=122 restores “Detenido”. |
| An ID denotes the same vehicle in storage, detail and delete. | 3.1–3.6 | Use two IDs differing only in case, and the reserved path fixtures. Delete one and verify the other survives. |
| Every rendered ID contributes exactly once to the list, marker collection and status counts when the map is available. | 4.2–4.6 | Select a vehicle, move its marker on refresh, then delete it. Inspect counts and selection at each step. |
| A failed or superseded fetch cannot make old data look fresh. | 5.1–5.5 | Delay a response across a delete; simulate an outage and reconnect. Assert snapshot identity, age and active request count. |
| Simulator totals reconcile when all workers exit. | 6.1–6.4 | Compare attempted transmissions with successful, expected rejection and unexpected failure counts after interruption. |
| A clean local launch, restart and external handoff have independently observable evidence. | 7.1–7.3, 8.1–8.3 | Rehearse both launch recipes and check the candidate-owned repository and video links during delivery. |
| A stream failure leaves one active refresh transport. | 9.1–9.2 | Disconnect a working stream during silence and observe a single five-second polling loop. |
