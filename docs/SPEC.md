# Fleet telemetry requirements

**Status** · Phase 0, proposed for owner approval on 2026-11-27.

An operator must be able to find a vehicle on a Bogotá map, tell whether it is moving or has stopped reporting, and see how fresh the information is. The reviewer must be able to reproduce those observations locally and trace each outcome to a test or demo step.

The assessment PDF (§§03–06) defines the evaluation. The accompanying project brief fixes the stack and expands the three-vehicle minimum to five. User-facing copy, API messages, README and presentation guide are in Spanish. Code, technical specifications and commit messages are in English.

## Acceptance criteria

| ID | WHEN | The system SHALL | Evidence required |
|---|---|---|---|
| GPS-1 | A client posts a valid JSON reading to `/gps` | Persist one reading, create or update its vehicle, and return 201 with the stored reading. | API integration test for first and subsequent readings. |
| GPS-2 | The body is malformed, is not an object, or fails any field rule in DESIGN | Return 400 with Spanish field-specific diagnostics. Leave both tables unchanged. | Parameterized invalid inputs and database assertions. |
| GPS-3 | Two valid posts overlap for one ID | Store both readings under one vehicle. Publish a snapshot consistent with their serialized write order. | Concurrent first-create and update tests on MySQL. |
| STATE-1 | A first valid reading arrives, or either coordinate changes at six decimal places | Set the last movement time to server receipt. Subsequent identical positions refresh signal only. | Injected-clock examples, rounding boundary and old device timestamp. |
| STATE-2 | A client reads a vehicle | Evaluate signal first. More than 120 s since receipt gives “Sin señal”. Otherwise at most 60 s since movement gives “En movimiento”. All other cases give “Detenido”. | Cases at 59/60/61 and 119/120/121 s, including a state transition without a write. |
| API-1 | A client requests the list or an existing detail | Return 200 with the exact snapshot fields in DESIGN. Sort the list by ID. An empty fleet returns `[]`. | Contract assertions and bounded query count as fleet grows. |
| API-2 | A client deletes an existing ID | Delete its vehicle and readings together, then return an empty 204. Missing detail or repeated delete returns the specified 404. A subsequent valid post recreates the ID. | Integration tests for cascade, unrelated vehicle, 404 and recreation. |
| UI-1 | The operator opens the panel | Show a loading state, then a list with ID, coordinates, status and local last-receipt time. Show matching status counts. An empty result displays “Aún no hay vehículos reportando”. | Populated and empty browser runs, narrow and wide screens. |
| UI-2 | A successful snapshot arrives | Place one marker per vehicle at its latest position, with visible map attribution. Selecting its list entry opens its popup. Selecting its marker highlights the same list entry. Popup includes ID, status and local receipt time. | Browser run with selection in both directions and position updates. |
| UI-3 | The panel stays open | In polling mode, request immediately, then 5 s after each completed request. Age since the last successful snapshot ticks every second. Preserve zoom, pan and selection across updates while the ID exists. | Delayed fetch, clock and map interaction checks. |
| UI-4 | A request fails or the network recovers | Display a connection error, retain the last successful snapshot and its age, retry automatically, and clear the error upon success. With no previous success, show the error without reporting an empty fleet. | Fail then restore the API with the browser open. |
| UI-5 | The operator chooses to delete | Identify the ID in a keyboard-accessible confirmation. Cancel preserves the vehicle. Confirm sends one DELETE, reconciles list, map and counts, and reports a failure if deletion fails. | Cancel, success, stale 404, retry and focus restoration. |
| SIM-1 | The simulator runs with defaults | Operate five concurrent vehicles in the Bogotá bounds, sending every 3–5 s per active vehicle. Three move, one holds position for over 90 s, and one resumes after about 150 s of silence. | Seeded run showing all three statuses simultaneously and subsequent signal recovery. |
| SIM-2 | Errors are enabled, the API is offline, or the operator presses Ctrl+C | Inject invalid data with default probability 0.10, identify each fault and response, back off on network failure and exit cleanly with totals. | Seeded samples, outage/recovery and interrupt. |
| OPS-1 | A reviewer starts from a clean checkout | Provide local startup in at most three commands, a persistent MySQL volume, health checks, optional simulator profile and a single documented test command. Document the native prerequisites and startup path too. | Cold Compose startup, native setup rehearsal and restart with retained data. |
| DOC-1 | The candidate prepares the submission | Supply Spanish README with actual dashboard capture, API examples, architecture, decisions, cache reflection, AI report and video link. Supply a timed presentation guide. | Walk README instructions and check §06 submission items against evidence. |
| BONUS-1 | The core passes and the optional stream is enabled | Deliver snapshots on new committed readings and about every 3 s, send keepalives and switch automatically to the 5 s polling loop on failure. | Demonstrate updates during silence and forced disconnect with a single active transport. |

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
