# AeroSentinel — Submission Package

## Included

- Full FastAPI/SQLite backend and React/TypeScript frontend source, with backend and frontend tests.
- Local setup and feature/architecture/model/testing documentation.
- Bundled sample video/scenario fixtures needed for a clean local demo.
- Final PDF report and current benchmark summary/raw samples, with historical comparison files explicitly labelled where applicable.
- Final narrated walkthrough: `recordings/AeroSentinel_FlytBase_Walkthrough_Final.mp4`.
- Original canonical demo: `recordings/AeroSentinel_Demo.mp4`, preserved byte-for-byte.
- Voice-over transcript, cue timeline, measured narration manifest, and a curated set of walkthrough stills.
- Passing current test/build/playback logs in `validation-logs/submission/`.

Runtime databases, uploaded clips, generated frame caches, `node_modules`, virtual environments, raw recorder WebM, failed/obsolete candidates, and inspection screenshots are omitted. The application creates local runtime data on first launch. No API key, user password, bearer token, or real account is included.

## Quick start

See `SETUP.md` for complete instructions. At a high level:

1. Create a Python virtual environment and install `backend/requirements.txt`.
2. Run the FastAPI service from `backend/` on port 8000.
3. Install frontend dependencies from `frontend/`, then run Vite on port 5173.
4. Open the frontend and register a local account. No physical drone or external API key is required for the default offline path.

## Final walkthrough and original demo

`recordings/AeroSentinel_FlytBase_Walkthrough_Final.mp4` is 474.895 s (7:54.895), 1280×800 H.264/AAC, 25 fps video and 48 kHz mono audio. Picture and synthetic narration use a uniform 1.12× rate. A complete native Chromium playback at 1.0× ended normally: 11,872 frames presented, zero dropped, no media/page errors. WebAudio RMS sampling observed energy in all ten timed cue intervals; this does not establish intelligibility, voice quality, or A/V synchronization. No independent ASR transcript or subjective audition was performed. Fresh decoded-frame spot checks show the benchmark page at 420, 450, and 465 seconds, a sign-in page at 470 seconds, and the public landing page at 472 and 474.75 seconds. This resolves the timestamp discrepancy: 420 seconds is the benchmark; the sign-in view appears later. The white interstitial was in a superseded candidate, not the final video.

`recordings/AeroSentinel_Demo.mp4` is the separate prior canonical 7:09.159 H.264/AAC demo and remains unchanged (SHA-256 `8880a6c11e4d9d9f1dda5650ad6c14598ef66b731076bc4c8ec1ca6d0f8def5c`).

The narration is synthetic AI-generated masculine Indian English, not applicant-recorded. Telemetry and scenario fixtures are simulated. The default vision provider is a heuristic OpenCV analyzer, not a trained semantic detector. No physical drone or flight controller is connected.

## Verification summary

| Check | Result |
|---|---|
| Backend pytest | 87 passed; one third-party OpenTelemetry deprecation warning |
| API smoke | 49 passed, 0 failed; isolated data directory |
| Frontend Vitest | 28 passed across 11 files |
| Generic browser E2E | 55 passed, 0 failed |
| Responsive audit | 20/20 route/viewport checks passed (375, 768, 1024, 1440 px) |
| Production build | TypeScript + Vite succeeded; 799.09 kB JS chunk exceeds Vite's 500 kB advisory threshold |
| Fresh-extraction verification | All packaged-file hashes verified; backend 87, API smoke 49, frontend 28, and production build passed on an extracted copy |
| Full playback | 474.895 s in Chromium at 1.0×; 11,872 presented frames, 0 dropped, no media/page errors |

Logs are under `validation-logs/submission/`. Extracted tests used the workspace's Python virtual environment and existing frontend dependency tree for execution; neither environment is packaged. The build advisory is not a build failure.

## Benchmark caveat

The latest isolated SQLite FTS5 run at 25,000 frames measured search p50 10.202 ms / p95 23.008 ms, insert throughput 104.2 frames/s, and dashboard p50 0.404 ms. Each read scale verified exact row counts; p95 is nearest-rank across 25 searches. The latest p95 is below the formal <50 ms feature target but above the separate 20 ms audit threshold. The 20 ms figure is not a stable SLA. These are local single-machine results, not production-capacity evidence. See `reports/scalability_results.txt`, `reports/scalability_raw_samples.json`, and `docs/testing.md`.

## Integrity files

`SHA256SUMS.txt` lists package file hashes other than itself. The adjacent `AeroSentinel_Submission_Final.zip.sha256` sidecar is the checksum for the ZIP archive. Verify the archive with `unzip -t AeroSentinel_Submission_Final.zip` (or your platform's ZIP integrity tool) and compare the sidecar SHA-256 before extracting.
