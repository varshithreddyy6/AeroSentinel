# AeroSentinel — QA & Verification

## Current verification snapshot

All suites below were rerun for this submission. Backend pytest and API smoke used fresh isolated data directories; browser checks used the isolated local API/Vite instance. The successful final logs are under `validation-logs/submission/`.

| Suite | Command / method | Result |
|---|---|---|
| Backend pytest | `.venv/bin/python -m pytest -q backend/tests` | **94 passed, 0 failed**; one third-party OpenTelemetry deprecation warning |
| API smoke | `.venv/bin/python scripts/smoke_test.py` | **49 passed, 0 failed** |
| Frontend unit tests | `npm test -- --run` from `frontend/` | **28 passed, 0 failed** across 11 files |
| Generic browser E2E | `node scripts/e2e_test.mjs` against local API + Vite | **55 passed, 0 failed** |
| Responsive browser audit | Authenticated Playwright, five routes × four widths | **20/20 passed**, no horizontal overflow at 375, 768, 1024, or 1440 px |
| TypeScript + production bundle | `npm run build` from `frontend/` | **Passed**; initial chunk 278.94 kB (92.93 kB gzip) after route-level code splitting; Recharts is a lazy 357.05 kB chunk |
| Narrated walkthrough | Full decode + native Chromium playback at 1.0× | **474.895 s**, 1280×800 H.264/AAC; ended normally, 11,872 presented frames, zero dropped, no media or page errors |
| Audio cue sampling | WebAudio RMS during the ten recorded cue windows | Non-zero audio energy observed in every cue interval; this is not a subjective voice review, independent ASR, or an A/V-sync verdict |

The recorder completed all ten route-verified scenes, including simulated monitoring and patrol lifecycle, alert acknowledgement, Mission Control T+0, logout/revocation, protected-route denial, and restoration of the public landing page. The 401 responses in the generic E2E log are intentional: the runner seeds an expired prior-session token and verifies that a fresh login survives a late 401.

## Backend pytest coverage

| Area | Coverage |
|---|---|
| Health and authentication | Health/OpenAPI, registration/login, protected routes, invalid/revoked tokens |
| Monitoring lifecycle | Start/pause/resume/stop, telemetry persistence, simulation labels and timestamps |
| Video processing and indexing | Upload validation, frame extraction, idempotency, FTS5 and structured search, frame detail/image access |
| Scenarios, events and alerts | Five deterministic scenarios, event correlation, evidence-linked alerts, rule-stored recommended actions, acknowledgement and cooldown behavior |
| Dynamic/emergency QA | Timestamped labelled person-at-garage drill; verifies event/alert evidence, simulated provenance, recommendation and FTS5 lookup |
| Analyst | Offline evidence-grounded answers, LangChain tool objects, rule-grounded low-battery recommendation, conversation persistence, summaries and missing-evidence behavior |
| Patrol stream | Start/pause/resume/stop/reset, MJPEG headers, short-lived session-bound tokens, persisted frame/video links, pause-aware mission clock, path containment, cross-user isolation and cleanup |
| Account deletion | Removes FK-dependent tracks/conversations and owned files while preserving files outside app-owned roots |
| Time-window rules | Midnight/high-risk rules, timezone boundaries, date rollover and cross-timezone cases |
| End-to-end backend workflow | Upload → frame extraction → provider-labelled observations → event/alert evidence → FTS5 search → analyst follow-up → summary → frame image |

The patrol tests require the bundled demo video and fail if expected worker, frame, or session paths do not work; they do not silently skip those cases.

## API smoke flow

`scripts/smoke_test.py` exercises health/authentication; simulated telemetry start/pause/resume/stop; all five deterministic scenarios; rule-generated events and alerts; bundled-video upload and OpenCV processing; frame/image retrieval; FTS5 and structured search; analyst questions/conversation history; and dashboard summary. The current run reports 49/49 passing checks.

## Frontend and browser QA

The 28 Vitest checks across 11 files cover landing/sign-in, auth restoration and delayed-401 handling, feature navigation, frame search, uncalibrated confidence display, monitoring controls, selected-scenario session targeting, disabled-query guards, `FrameImage` token lifecycle, timestamp formatting, and server-side logout revocation with local-clear fallback.

The 55-check generic Playwright journey verifies the landing/sign-in flow, all 14 feature cards, monitoring start/pause/resume/stop/recovery, video upload and frame extraction, same-session scenario loading, alerts and acknowledgement, FTS search, analyst response, analytics, logout and blocked protected routes. The responsive runner separately checks `/`, `/live-operations`, `/mission-control`, `/video-analysis`, and `/scalability.html` at 375, 768, 1024, and 1440 pixels.

## Narrated walkthrough media

`recordings/AeroSentinel_FlytBase_Walkthrough_Final.mp4` is the submission walkthrough: 474.895 seconds (7:54.895), 1280×800, H.264/AAC, 25 fps video and 48 kHz mono audio. The playback mux applies the same 1.12× speed to video and narration. The final picture remains on the public landing screen near the end. A previously reviewed candidate showed a white interstitial around 420 seconds; the replacement candidate was reviewed at that point and shows the benchmark page, followed by the closing landing screen. The media is kept within the eight-minute delivery limit.

The final file was fully decoded by FFmpeg and played from start to finish in Chromium's native HTML media element at 1.0×. Chromium reported 474.895 seconds and 1280×800, ended normally with no media/page errors, presented 11,872 frames, and dropped none. WebAudio sampled 1,899 times; every one of the ten cue intervals had RMS energy. These metrics do **not** establish intelligibility or A/V sync: there was no human audition, independent ASR transcript, or dedicated lip/sync review.

The cue map uses raw capture offsets in `recordings/recording_timeline_submission.json`; the processed clip lengths and output presentation offsets are in `recordings/narration_new/manifest.json`. The voice is synthetic AI-generated masculine Indian English (`en-IN`), not applicant-recorded. Telemetry and scenario fixtures are simulated; the default vision provider is a local OpenCV heuristic, not a trained semantic detector. No physical drone is connected. The raw intermediate WebM and inspection screenshots are excluded from the submission archive. The original `recordings/AeroSentinel_Demo.mp4` canonical H.264/AAC demo remains unchanged (SHA-256 `8880a6c11e4d9d9f1dda5650ad6c14598ef66b731076bc4c8ec1ca6d0f8def5c`).

The playback report and timestamp screenshots are in `validation-logs/submission/video-playback.json` and `.submission-inspection/submission-playback/`. The latter is inspection-only and not part of the archive.

## Vision evaluation and scalability

- `scripts/evaluate_vision.py` evaluates the offline heuristic provider on a small synthetic image set. The fixture metrics in `reports/evaluation_results.txt` are not real-world accuracy evidence; the provider is not a semantic VLM.
- `scripts/scalability_experiment.py` uses production SQLAlchemy models and trigger-maintained SQLite FTS5 with a fresh isolated database per scale. Each search/dashboard run verifies exact frame-row count before timing; p95 is nearest-rank across 25 searches (five terms × five repetitions).

| Frames | Insert throughput | FTS5 p50 | FTS5 p95 | Dashboard p50 |
|---:|---:|---:|---:|---:|
| 1,000 | 1,658.3 frames/s | 0.371 ms | 0.620 ms | 0.060 ms |
| 5,000 | 731.0 frames/s | 1.306 ms | 2.310 ms | 0.097 ms |
| 10,000 | 255.9 frames/s | 3.284 ms | 5.969 ms | 0.150 ms |
| 25,000 | 104.2 frames/s | 10.202 ms | 23.008 ms | 0.404 ms |

The latest 25k p95 (23.008 ms) meets the formal `<50 ms` feature target but exceeds the separate 20 ms audit threshold. The 20 ms figure is not an SLA. A prior corrected run measured 16.661 ms p95 and an earlier run 37.286 ms; load-dependent variation is expected. These are local single-machine SQLite measurements, not production-capacity evidence. See `reports/scalability_results.txt`, `reports/scalability_raw_samples.json`, and `frontend/public/scalability.html`.

## Known limits and scope choices

- Telemetry and scenario data are simulated; the system is not connected to an aircraft or live surveillance feed.
- Default vision is heuristic OpenCV analysis. Gemini VLM mode was not exercised because it needs an API key.
- The default analyst uses a deterministic offline planner. The optional hosted LangGraph ReAct path was not exercised because it needs an API key; generated answers still require human review against evidence.
- Repeated-vehicle association is labelled probable, not confirmed identity.
- Project deployment is local-only (FastAPI + SQLite). No GitHub push or collaborator invitation was made.
