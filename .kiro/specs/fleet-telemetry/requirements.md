# Fleet telemetry requirements

The operator uses one screen to locate vehicles and distinguish a stationary vehicle from a lost signal. The reviewer reproduces the same observations locally. The 2026-11-27 approval covers the behavior below. Criterion numbers link the [technical design](design.md) to the [implementation plan](tasks.md).

## Glossary

- **Reading** — one submitted position, device timestamp and server receipt time.
- **Snapshot** — the latest accepted position and computed status for a vehicle at query time.
- **Last contact** — server receipt time of the latest accepted reading. **Last movement** — receipt time when the position last changed at six decimal places, or the first receipt.

The PDF (§§03–06) defines the evaluation. The project brief selects the stack and five simulated vehicles. User-facing copy, messages, README and presentation guide use Spanish. Code, technical specifications and commit messages use English.

## Requirement 1. Receive GPS readings

**User story** · As a device integrator, I want to submit coordinates and know which reports were accepted.

### Acceptance criteria

1. **1.1** WHEN a client posts a valid JSON object to `/gps`, the system SHALL store one reading and return 201 with its normalized device time and server receipt time.
2. **1.2** WHEN a required field is missing or invalid, the system SHALL return 400 with the affected field names and descriptive Spanish messages, leaving both tables unchanged.
3. **1.3** WHEN the payload is malformed JSON or its root is not an object, the system SHALL return 400 with a body-level diagnostic in the same error envelope.
4. **1.4** WHEN valid posts overlap for one vehicle ID, the system SHALL store every accepted reading exactly once per request under one vehicle, with the visible snapshot matching serialized write order.
5. **1.5** WHEN a device submits an ISO date-time, the system SHALL normalize offsets to UTC, interpret a missing offset as UTC and retain device time separately from receipt.
6. **1.6** WHEN validating a reading, the system SHALL require a trimmed string ID of 1–64 characters, a valid ISO date-time, and finite JSON numbers for latitude [−90, 90] and longitude [−180, 180], including the endpoints.

## Requirement 2. Classify the last known position

**User story** · As a dispatcher, I want to distinguish a stationary vehicle from one that stopped transmitting.

### Acceptance criteria

1. **2.1** WHEN a vehicle reports for the first time, the system SHALL use its receipt time for both last movement and last contact.
2. **2.2** WHEN a later report arrives, the system SHALL refresh last contact and update the movement clock only if either coordinate differs after rounding to six decimal places.
3. **2.3** WHEN more than 120 s have elapsed since last contact, the system SHALL report “Sin señal”.
4. **2.4** WHEN last contact is at most 120 s old and last movement is at most 60 s old, the system SHALL report “En movimiento”.
5. **2.5** WHEN last contact is at most 120 s old and last movement is older than 60 s, the system SHALL report “Detenido”.
6. **2.6** WHEN a caller reads the fleet during silence or after a delayed device report, the system SHALL evaluate status at server read time using server receipt clocks.

## Requirement 3. Inspect and remove vehicles

**User story** · As an API consumer, I want to retrieve the current fleet and reliably remove a vehicle and its history.

### Acceptance criteria

1. **3.1** WHEN the list is requested, the system SHALL return 200 with one snapshot per vehicle, ordered by ID, or `[]` for an empty fleet.
2. **3.2** WHEN an existing vehicle is requested, the system SHALL return 200 with exactly `vehicle_id`, `last_lat`, `last_lng`, `last_seen` (UTC with `Z`) and `status`, using the same shape in list and detail.
3. **3.3** WHEN an existing vehicle is deleted, the system SHALL remove it and its readings atomically, preserve other vehicles and return 204 with an empty body.
4. **3.4** WHEN a requested or deleted vehicle is absent, the system SHALL return 404 with `{"error":"Vehículo no encontrado"}`.
5. **3.5** WHEN a new valid reading is accepted after deletion, the system SHALL recreate the vehicle with fresh history.
6. **3.6** WHEN a device registers an accepted ID, the system SHALL make that ID addressable through both detail and delete routes, including IDs with reserved path characters.

## Requirement 4. Operate the fleet panel

**User story** · As a dispatcher using a phone or desktop, I want to locate and act on a vehicle from one screen.

### Acceptance criteria

1. **4.1** WHEN fleet data is loading or the first successful response is empty, the system SHALL show the corresponding loading state or “Aún no hay vehículos reportando”.
2. **4.2** WHEN a populated snapshot arrives, the system SHALL show each vehicle’s ID, coordinates, local last transmission time and text/icon/color status, with counts derived from that snapshot.
3. **4.3** WHEN the map first receives vehicles, the system SHALL frame their positions and show one selectable marker per ID with visible OpenFreeMap, OpenMapTiles and OpenStreetMap attribution.
4. **4.4** WHEN the operator selects a vehicle in the list or on the map, the system SHALL select the same ID in both views and show its ID, status and local receipt time in the popup.
5. **4.5** WHEN a later snapshot arrives, the system SHALL update markers in place and retain the operator’s viewport and selection while the selected vehicle exists.
6. **4.6** WHEN the operator requests deletion, the system SHALL identify the vehicle in a keyboard-accessible confirmation, preserve it on cancel, and reconcile both views after confirmed deletion or an already-absent response.
7. **4.7** WHEN map tiles fail or graphics support is unavailable, the system SHALL keep the vehicle list and actions usable and communicate the map failure.

## Requirement 5. Observe freshness and connectivity

**User story** · As a dispatcher, I want to know whether the displayed positions are current.

### Acceptance criteria

1. **5.1** WHEN the panel opens in polling mode, the system SHALL fetch immediately and schedule each subsequent request five seconds after the previous one settles.
2. **5.2** WHEN a snapshot succeeds, the system SHALL record its completion time and update the visible age locally every second.
3. **5.3** WHEN a refresh fails, the system SHALL retain the last successful data and its age, show a connection banner and retry automatically; on first-load failure show the error without an empty-fleet message.
4. **5.4** WHEN the connection recovers, the system SHALL replace the snapshot and clear the connection error.
5. **5.5** WHEN the view unmounts or an older request resolves after deletion, the system SHALL cancel or discard obsolete work so that stale responses cannot overwrite the latest view.

## Requirement 6. Demonstrate fleet behavior

**User story** · As the candidate, I want to reproduce movement, silence and bad input during the demo.

### Acceptance criteria

1. **6.1** WHEN the default simulator runs, the system SHALL operate five concurrent vehicles in the Bogotá bounds, sending every 3–5 s per active vehicle.
2. **6.2** WHEN the default profiles run beyond 150 s, the system SHALL demonstrate three moving vehicles, one stationary for over 90 s and one resuming after about 150 s of silence.
3. **6.3** WHEN fault injection is enabled, the system SHALL choose invalid requests with default probability 0.10 and log the fault, HTTP status and API message.
4. **6.4** WHEN the API is unavailable or the simulator receives Ctrl+C, the system SHALL use bounded network timeouts and retry backoff during outages, then shut down cleanly on interrupt with reconciled outcome counts.

## Requirement 7. Run and verify locally

**User story** · As a technical reviewer, I want to start the complete demo from a clean checkout and repeat its tests.

### Acceptance criteria

1. **7.1** WHEN the documented prerequisites are available, the system SHALL provide Compose and native startup paths of at most three commands each and one documented test command.
2. **7.2** WHEN the Compose stack starts or restarts, the system SHALL wait for database readiness before the API, retain readings on normal restart and run the simulator on request.
3. **7.3** WHEN a health probe queries `/health`, the system SHALL return 200 when the API can query the database and 503 when it cannot.

## Requirement 8. Submit reproducible evidence

**User story** · As the candidate, I want to explain the implementation and the actual contribution of AI.

### Acceptance criteria

1. **8.1** WHEN a reviewer opens the README, the system SHALL provide Spanish instructions, an actual panel capture, API examples, architecture and decisions, including the database/cache deletion reflection in the candidate’s own words.
2. **8.2** WHEN the candidate prepares the AI report, the system SHALL identify tools and delegated tasks and cite a genuine correction from the development log.
3. **8.3** WHEN the submission is ready, the system SHALL provide descriptive feature history in a public repository, a presentation guide and an unlisted YouTube link to the 3–7 minute face-and-screen demonstration.

## Requirement 9. Stream snapshots (conditional bonus)

**User story** · As a dispatcher, I want to receive prompt updates with graceful fallback.

### Acceptance criteria

1. **9.1** WHEN the core checks pass and SSE is enabled, the system SHALL emit committed updates and timed snapshots about every three seconds with keepalives so silence transitions are visible.
2. **9.2** WHEN the stream disconnects, the system SHALL fall back automatically to a single five-second polling loop.

## Submission evidence

| PDF dimension | Weight | What the reviewer can inspect |
|---|---:|---|
| Functionality | 30% | Live POST → DB → list/map, three statuses and confirmed deletion |
| Code quality | 20% | Readable feature commits, pure state rule, thin HTTP boundary, typed client |
| Error handling | 15% | Invalid samples and their exact responses, simulator retry, stale dashboard |
| Documentation | 20% | Reproducible setup, decisions, cache reflection in the candidate’s own words |
| AI report | 10% | Tools, delegated work and a genuine error/correction backed by the session log |
| Bonus | 5% | Tests, Compose and SSE if its acceptance check passes |

Delivery includes a public Git repository with descriptive history and an unlisted YouTube video with the candidate’s face, screen and explanation. Target 5–6 minutes within the PDF’s 3–7 minute range. The candidate owns the recording, publication and final wording. Suggested assessment duration is 3–5 calendar days from receipt.
