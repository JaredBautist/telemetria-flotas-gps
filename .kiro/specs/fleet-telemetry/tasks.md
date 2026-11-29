# Implementation plan

Work from the [requirements](requirements.md) and [design](design.md). The numbered phases run in dependency order. Complete a task only after its evidence passes. Tests precede behavior changes. Commit working features independently. Append observed AI corrections to [the AI log](../../../docs/ai-log.md) as they occur.

- [x] 1. Contract baseline
  - [x] 1.1 Review the assessment, agree the API and state rules, and map acceptance criteria to evidence.
    - The approved baseline is recorded in commit 346c960. All three spec documents now live together under .kiro/specs/fleet-telemetry.
    - _Requirements: 1.1, 2.1, 3.1, 4.2, 5.1, 6.1, 7.1, 8.1, 9.1_

- [x] 2. Phase 1 · Backend foundation and ingestion
  - [x] 2.1 Set up Django/DRF, MySQL configuration, CORS, JSON error handling and the health route.
    - Probe /health with the database reachable and unavailable. Check required environment settings and the explicit SQLite test switch.
    - _Requirements: 7.3_
  - [x] 2.2 Create Vehicle and GpsReading with constraints, FK and the history index.
    - Inspect migration SQL. Apply, reverse and reapply it on a disposable MySQL 8 database.
    - _Requirements: 1.1, 1.4, 3.3_
  - [x] 2.3 Validate the POST boundary and serialize 201 and 400 responses.
    - Test each missing/null/wrong type, invalid JSON and root shapes, range endpoints, non-finite values, timezone normalization and out-of-range dates. Assert unchanged storage on 400.
    - _Requirements: 1.1, 1.2, 1.3, 1.5, 1.6_
  - [x] 2.4 Persist the reading and update receipt/movement clocks in a single transaction.
    - Test first and repeated posts, six-decimal movement and rollback. Overlap first-create and update requests on real MySQL and compare the snapshot with the last serialized reading.
    - _Requirements: 1.1, 1.4, 2.1, 2.2, 2.6_

- [x] 3. Phase 2 · Read and delete
  - [x] 3.1 Implement the pure status rule and ordered snapshot queries.
    - Exercise 59/60/61 and 119/120/121 s with an injected clock. Check list/detail shape, empty list, missing ID and fixed list query count as the fleet grows.
    - _Requirements: 2.3, 2.4, 2.5, 2.6, 3.1, 3.2, 3.4_
  - [x] 3.2 Implement delete, cascade and ID addressing.
    - Check an empty 204, repeated 404, unrelated survivors and recreation. Round-trip VH-001, A/B, .., ~ and stream. Race ingestion and deletion on MySQL.
    - _Requirements: 3.3, 3.4, 3.5, 3.6_

- [x] 4. Phase 3 · Simulator
  - [x] 4.1 Implement seeded movement, stationary and silence profiles with CLI options.
    - Run the default fleet beyond 150 s and capture all three statuses together and the return of VH-004.
    - Evidence 2026-11-28 on MySQL 8: at 135 s the fleet showed VH-001/002/005 moving, VH-003 stopped and VH-004 without signal; VH-004 reported again 150 s after its silence began. Totals: 167 sent, 143 OK, 24 expected, 0 unexpected.
    - _Requirements: 6.1, 6.2_
  - [x] 4.2 Implement fault injection, backoff and interruptible shutdown.
    - Test probabilities 0 and 1 and the distribution over a larger seeded sample. Disconnect and restore the API, then interrupt and reconcile totals.
    - Evidence 2026-11-28: with the API stopped, retries backed off 3 → 6 s and returned to 201 once it restarted. Ctrl+C during a 24 s backoff exited at once with 7 + 1 + 12 = 20 attempts.
    - _Requirements: 6.3, 6.4_

- [x] 5. Phase 4 · Operator panel
  - [x] 5.1 Build the typed HTTP client, useVehicles and local freshness clock.
    - Test long requests, unmount, stale responses and outage/recovery. Count requests while the age ticks. Use Vitest for time formatting and status presentation.
    - Evidence 2026-11-28: Vitest covers ID path encoding against the API fixtures, age text, local time and status counts. In Chromium with the live simulator, stopping the API kept the five rows, the age kept counting and the banner appeared. The banner cleared on the first successful poll after restart. A delete discards older in-flight responses through a generation counter.
    - _Requirements: 5.1, 5.2, 5.3, 5.4, 5.5_
  - [x] 5.2 Build the responsive list, counts, confirmation and linked map.
    - Check selection both ways, cancel/confirm and stale 404, focus return, pan/zoom, position changes, attribution, tile failure and local timestamps. Inspect 390/768/1440 px and light/dark themes in a browser. Capture a real frame.
    - Evidence 2026-11-28: Playwright on Chromium at 390/768/1440 px in light and dark themes, with no console errors. "Ver en mapa" opened the VH-003 popup, and clicking a marker selected its row. Escape closed the dialog and returned focus to its trigger. Confirming removed VH-005 and announced it. The attribution reads OpenFreeMap © OpenMapTiles, OpenStreetMap. The real frame is docs/captura-panel.png. The maplibre worker is served from public/ because bundling breaks its relative URL.
    - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7_

- [x] 6. Phase 5 · Reproducible delivery
  - [x] 6.1 Package MySQL, API and standalone Next.js with a simulator profile, health dependencies and secret setup.
    - Rehearse both startup paths from a clean checkout and verify retained data after restart. Run backend, simulator, frontend and MySQL integration checks via one command. Record the commands and outcomes.
    - Evidence 2026-11-28 from a copy of the tracked files: `./scripts/setup-local` created an owner-only .env. `docker compose up --build -d` became healthy in order db → api → web. `./scripts/test` passed 42 backend tests on MySQL 8, 5 simulator tests and 5 Vitest tests. The simulator profile reached the API at http://api:8000. curl returned 201, 400 (missing field), 400 (lat 91), 200, 204 and 404. Five vehicles survived `down` + `up`. Playwright saw the production web build draw the map with no console errors. Natively, `run-local` served the API (uvicorn) and the panel (200), and `run-simulator` sent 10 attempts with 0 unexpected. Not rehearsed: the MySQL provisioning inside `setup-local --native`. This machine's only native MySQL belongs to another project.
    - _Requirements: 7.1, 7.2, 7.3_

- [x] 7. Phase 6 · Optional transport
  - [x] 7.1 Add SSE only after the core acceptance checks pass.
    - Under ASGI, check post-commit emissions, periodic snapshots during silence, keepalives and disconnect cleanup. Force fallback and count polling loops. Record the decision if this bonus is deferred.
    - Evidence 2026-11-28: four AsyncClient tests cover the first event, a change sent before the timed snapshot, timed snapshots during silence, and 405 while a vehicle named `stream` stays reachable at `~c3RyZWFt`. Under uvicorn with MySQL, a POST appeared in the next event before the 3 s tick. A client disconnect left no errors in the API log. In Chromium, a new vehicle showed up in 0.32 s with zero GET /vehicles requests. Stopping the API switched the panel to polling with the banner, and after recovery it made 2 requests in 11 s, a single loop. Shutdown waits at most 2 s for open streams. Limit: the change signal stays inside one process.
    - _Requirements: 9.1, 9.2_

- [x] 8. Phase 7 · Candidate handoff
  - [x] 8.1 Complete the Spanish README, capture, Mermaid architecture, curl examples, cache reflection and AI report.
    - Verify 201, both required 400s, 200, 404 and 204. Explain retention, stale cache repopulation, invalidation retries, TTL and in-flight writes. Mark the personal draft with `<!-- REESCRIBIR CON MIS PALABRAS -->` until the candidate revises it. Support each AI correction with the development log.
    - Evidence 2026-11-28: the README covers both startup paths, the real capture, Mermaid architecture, decisions, curl examples (201/400/200/204/404 checked on Compose), the cache reflection and the AI report. The reflection and the report carry the rewrite marker. Each AI correction cites a row in docs/ai-log.md.
    - _Requirements: 8.1, 8.2_
  - [x] 8.2 Rehearse and deliver the presentation.
    - Prepare a private 5–6 minute script, kept out of the repository, with simulator faults, dashboard, code walkthrough and interviewer questions. Candidate finalizes the reflection, publishes the repository and records/uploads the unlisted video. Keep the candidate-owned `TODO: enlace YouTube no listado` placeholder until its link exists. Verify both links.
    - Evidence 2026-11-29: the candidate recorded the face-and-screen demo and published it as unlisted. The README links https://youtu.be/0_nI6vt8I6g and the repository is public at github.com/JaredBautist/telemetria-flotas-gps.
    - _Requirements: 8.1, 8.3_
