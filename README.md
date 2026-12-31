# AeroSentinel — Drone Security Analyst Agent

A full-stack **Drone Security Analyst** application that turns drone/surveillance
footage into an evidence-backed security intelligence workflow: live telemetry
monitoring, real video frame extraction with OpenCV, a configurable vision
pipeline, event detection & correlation, rule-based alerting, a database-backed
AI analyst (deterministic offline planner by default, optional real **LangChain**
ReAct + LLM backend), a simulated live-patrol streaming pipeline, and frame
indexing with SQLite FTS5.

Built as a self-contained, locally-deployable product under the **AeroSentinel**
brand, with a polished UI that faithfully replicates the Jocata fintech design
language (colour palette, typography, layout and hierarchy — applied as an
original adaptation, no proprietary branding or assets copied).

---

## Highlights

- **Real video processing** — frames are extracted from uploaded video with
  OpenCV (`cv2`) at a configurable sampling interval, then analyzed by a real
  vision pipeline. The default **heuristic** provider performs genuine image
  analysis (colour segmentation, blob detection, brightness and edge-density statistics)
  fully offline. A **Gemini** vision provider can be enabled with a key.
- **Simulated scenarios, clearly labelled** — five deterministic demo scenarios
  (normal activity, repeated vehicle, midnight loitering, restricted zone,
  drone safety) drive the full pipeline without a physical drone. Scenarios can
  create a new session or add evidence to an existing monitoring session. Every
  simulated observation is explicitly labelled `SIMULATED`.
- **Database-backed AI analyst** — the default offline deterministic planner
  answers through database tools (FTS search, events, alerts, telemetry), reports
  when evidence is missing, surfaces rule-recorded recommended actions, and
  exposes its tool calls. An optional LangChain ReAct backend can use an
  OpenAI-compatible LLM; that hosted-model path was not exercised in the current
  verification and should be reviewed for hallucinations.
- **Cross-domain indexing** — frames and detected-object descriptions use a
  trigger-synchronized **FTS5** index over captions, object descriptions and
  locations. Telemetry is stored and queryable by session/time, then aligned
  with frame evidence in patrol timelines; it is not part of the FTS5 index.
- **Rule-based alerts** — alerts are generated from persisted events evaluated
  against configured rules (loitering, restricted zone, repeated vehicle, low
  battery, altitude). They link to event evidence and the applicable rule; the
  dashboard does not use hardcoded alert examples.
- **Persistence** — all frames, events, alerts, conversations and telemetry live
  in SQLite and survive application restarts (not in-memory).
- **Simulated live patrol** — a real frame-by-frame streaming pipeline replays a
  prerecorded clip through OpenCV, samples frames at a bounded rate, analyzes
  them with the vision provider, and emits synchronized simulated telemetry on
  the same mission clock. A mission state machine (Docked → Launching → Patrol
  → Returning → Docked) with pause/resume/stop/**reset** controls drives the
  workflow. All content is explicitly labelled `SIMULATED PATROL — PRERECORDED VIDEO`.
  Exposed via the **Live Operations** and **Mission Control** pages.
- **Object track continuity** — detected objects are matched across frames into
  persistent tracks with first/last seen times and frame references. Matching is
  deterministic within a session and labelled as such (not cross-camera
  re-identification).

## Tech stack

| Layer | Technology |
|-------|-----------|
| Frontend | React + TypeScript + Vite + Tailwind CSS + shadcn-style UI + React Router + Recharts + Lucide |
| Backend | FastAPI + Pydantic + SQLAlchemy |
| AI | OpenCV heuristic / optional Gemini vision + real LangChain ReAct tools/agent (optional LLM; deterministic planner by default) |
| Database | SQLite + FTS5 |
| Testing | pytest (backend), Vitest + React Testing Library (frontend), Playwright (E2E) |

## Quick start

### Prerequisites
- Python 3.10+ (Python 3.13 verified)
- Node.js 20.19+ and npm 10+

### Backend (Terminal 1, from the project root)
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Windows PowerShell: use `py -m venv .venv`, then activate with
`.\.venv\Scripts\Activate.ps1` before installing dependencies.
The backend creates the SQLite database and FTS5 index automatically at
`data/database/drone_security.db` on first start.

### Frontend (Terminal 2)
```bash
cd frontend
npm install
npm run dev -- --host 0.0.0.0 --port 5173
```
The Vite dev server runs on `http://localhost:5173` and proxies `/api` to the
backend on port 8000.

### Local account access
Create a local account from the sign-in screen. Recording and E2E scripts use
run-specific disposable accounts; the narration capture authenticates before
screen recording so no identifier, password, or token appears in the video.
The pre-existing canonical MP4 predates that updated flow and is preserved
unchanged.

## Navigation model

The app follows a **hub-and-spoke** navigation flow (no permanent all-features
sidebar):

```
Landing → Sign in → Central Features Hub → Individual Feature Workspace
                            ↑                              ↓
                            └──── "Back to Features" ─────┘
```

From the Features Hub you enter any of the 14 feature workspaces; each has a
"Back to Features" control to return to the hub and pick another feature.

## The 14 features

| # | Feature | What it does |
|---|---------|--------------|
| 1 | **Live Drone Monitoring** | Start, pause, resume, and stop a simulated telemetry session; inspect validated battery, zone, altitude, heading, speed, and position. |
| 2 | **Mission Control** | Replay indexed video frames with telemetry, event markers, map position, and one synchronized mission timeline. |
| 3 | **Live Operations** | Run a simulated prerecorded patrol stream with frame analysis, mission-state controls, telemetry, incident feed, and deterministic object tracks. |
| 4 | **Video Analysis** | Upload real video; OpenCV extracts frames at a configurable interval; the vision pipeline analyzes and indexes them. |
| 5 | **Telemetry Monitoring** | Inspect simulated telemetry history and charts for altitude, battery, and speed. |
| 6 | **Event Detection & Activity Logs** | View correlated events (loitering, repeated vehicle, restricted zone, safety) with evidence. |
| 7 | **Security Alerts** | Rule-based alerts from persisted events; inspect evidence, recommended actions, and acknowledgement state. Scenario-generated events are labelled SIMULATED. |
| 8 | **Frame Explorer & Search** | Full-text (FTS5) and structured search across indexed frames; inspect frame detail, metadata, timestamps, and images. |
| 9 | **AI Security Analyst** | Ask evidence-backed questions over monitoring data with database tools and conversation history; deterministic offline planner by default, optional LangChain ReAct LLM backend. |
| 10 | **Contextual Event Summaries** | Generate a concise narrative for an event from its stored evidence and linked frames. |
| 11 | **Video Summarization** | Generate a session summary from stored events, observations, and telemetry, with evidence counts. |
| 12 | **Demo Scenarios** | Load five deterministic scenarios into a new or selected monitoring session and inspect their expected outcomes. |
| 13 | **System Analytics** | Dashboard with stat cards, object distribution chart, recent alerts, and sessions table. |
| 14 | **Testing & System Information** | Health, active configuration, API surface, and test-suite status. |

## API surface

49 API operations under `/api` in the generated OpenAPI schema (see `/api/health`, the schema at
`/api/openapi.json`, and Swagger UI at `/docs` on the backend host). Key groups:

- `/api/auth/*` — register, login, logout, me
- `/api/monitoring/*` — start/pause/resume/stop, sessions, status
- `/api/patrol/*` and `/api/patrol-stream/*` — replay timeline/tracks, patrol controls, status, short-lived stream tokens, MJPEG feed
- `/api/videos/*` — upload, upload-image, process, simulate, text `inject-frame`, list, status
- `/api/frames/*` — list, detail, **search (FTS5)**, image and short-lived image tokens
- `/api/events/*` — list, detail, summary
- `/api/alerts/*` — list, detail, acknowledge
- `/api/telemetry/*` — query telemetry
- `/api/analyst/*` — chat, summarize, conversations
- `/api/dashboard/summary`

## Testing

| Suite | Command | Result |
|-------|---------|--------|
| Backend pytest | `python -m pytest -q backend/tests` | 94 passed; 1 third-party deprecation warning (includes 7 audit-fix regression tests) |
| Frontend unit | `npm test -- --run` (in `frontend/`) | 28 passed across 11 files |
| TypeScript + production build | `npm run build` (in `frontend/`) | succeeds; route-level code splitting keeps the initial JS chunk at 278.94 kB (92.93 kB gzip); Recharts loads on demand (357.05 kB) |
| API smoke | `python scripts/smoke_test.py` | 49 passed, 0 failed (isolated data directory) |
| Generic browser E2E | `node scripts/e2e_test.mjs` | 55 passed, 0 failed |
| Updated demo journey | `scripts/demo_recording.mjs` | Ten scenes and closing checks completed; includes live patrol controls, alert acknowledgement, logout revocation and protected-route denial |
| Responsive browser audit | Authenticated Playwright, five routes × four widths | 20/20 passed at 375, 768, 1024, and 1440 px; no horizontal overflow |

The backend, frontend, isolated API smoke, generic browser E2E, production build,
responsive audit, and ten-scene narrated recorder were rerun for this submission.
Logs are curated under `validation-logs/submission/`; runtime databases and
inspection screenshots are excluded from the archive.

See [`docs/testing.md`](docs/testing.md) for details and the bugs found & fixed
during testing.

## Scalability

A corrected local benchmark (see [`reports/scalability_results.txt`](reports/scalability_results.txt)):

| Scale | Insert throughput | FTS5 search p50/p95 | Dashboard p50 |
|-------|------------------|---------------------|---------------|
| 1,000 frames | 1,658.3 fps | 0.371 / 0.620 ms | 0.060 ms |
| 5,000 frames | 731.0 fps | 1.306 / 2.310 ms | 0.097 ms |
| 10,000 frames | 255.9 fps | 3.284 / 5.969 ms | 0.150 ms |
| 25,000 frames | 104.2 fps | 10.202 / 23.008 ms | 0.404 ms |

The corrected run reseeds each scale before its read measurements and checks the
exact `frames` row count before timing; p95 uses nearest-rank over 25 searches.
The earlier isolated rerun is retained as an audit artifact but mislabeled its
1k/5k/10k search and dashboard rows (they queried the final 25k database); only
its insert rows and 25k read rows are valid. The previous recorded run is
preserved in `reports/scalability_results_previous_run.txt`. The latest isolated run measured 23.008 ms p95 and 104.2 frames/s at 25k. The
prior corrected run measured 16.661 ms p95 and 103.2 frames/s; an earlier
recorded run measured 37.286 ms p95 and 44.8 frames/s. The latest result meets
the formal feature-spec target of <50 ms p95 but exceeds a separate 20 ms audit
threshold. Neither threshold is a stable SLA. These are single-machine SQLite
measurements, not production-capacity evidence.

## Honest limitations

- **Telemetry is simulated.** No physical drone is connected; all telemetry is
  scripted and labelled `SIMULATED`.
- **Default vision provider is heuristic.** It performs real image analysis but
  is not a trained VLM; it detects colour regions and blobs, and its
  descriptions are colour/shape-based. It does not claim semantic understanding
  it does not have. A Gemini vision provider can be enabled with `GEMINI_API_KEY`.
- **Vehicle identity is "probable".** Without persistent vehicle tracking
  identifiers, repeated-vehicle correlation uses a documented heuristic and is
  labelled *probable*, not confirmed.
- **Hosted demo cold starts.** The free-tier Render backend sleeps when idle;
  the SPA now retries 502/503/504 and network failures a few times with a
  "Backend waking up…" notice, but a first request can still take ~30–60 s.
  An always-on instance or a scheduled keep-alive ping removes this entirely.
- **Local deployment.** SQLite + a single FastAPI process is the intended
  deployment. For heavy multi-user production workloads, move to PostgreSQL
  and a real vision model (documented in `docs/architecture.md`).

## Demo video (screen recording)

- **Final narrated walkthrough:** `recordings/AeroSentinel_FlytBase_Walkthrough_Final.mp4` — 474.895 seconds (7:54.895), 1280×800, H.264/AAC, 25 fps video and 48 kHz mono audio. Picture and synthetic narration were uniformly accelerated to 1.12× so the closing public landing screen remains in the capture and the file stays within the eight-minute delivery window.
- **Playback validation:** native Chromium played the complete file at 1.0× to 474.895 seconds; 11,872 frames were presented, zero dropped, no media error or page errors. WebAudio RMS sampling found energy during each of the ten cue ranges. This is technical playback/energy evidence only—not a subjective voice-quality review, independent transcript, or A/V-sync verdict. The replacement candidate shows the benchmark page at 420 s and the public landing page near the end; it replaces an earlier candidate that had a white interstitial in that section.
- `recordings/AeroSentinel_Demo.mp4` remains the original 7:09.159 H.264/AAC canonical demo, preserved byte-for-byte (SHA-256 `8880a6c11e4d9d9f1dda5650ad6c14598ef66b731076bc4c8ec1ca6d0f8def5c`). It is separate from the final narrated walkthrough.
- Voice is synthetic AI-generated masculine Indian English (`en-IN`), not applicant-recorded. Telemetry and scenario fixtures are simulated; the default vision provider is a local OpenCV heuristic, not a trained semantic detector. No physical drone or flight controller is connected.

### Narration cue start–end (final presentation timeline)

| Cue | Scene |
|----:|-------|
| 0:02.048–0:37.071 | Features Hub |
| 0:38.287–1:14.741 | Live Drone Monitoring |
| 1:15.942–1:51.938 | Deterministic Scenarios |
| 1:53.329–2:29.620 | Video Analysis |
| 3:03.364–3:38.473 | Frame Explorer and Search |
| 3:45.109–4:20.554 | Security Alerts and Recommended Actions |
| 4:39.945–5:13.433 | AI Security Analyst |
| 5:37.330–6:08.905 | Mission Control Replay |
| 6:16.981–6:49.706 | Video Summarization |
| 6:57.841–7:45.984 | Scalability and Closing |

The transcript is [`docs/demo_voiceover_script_New.md`](docs/demo_voiceover_script_New.md). The cue data and processed narration manifest are in `recordings/recording_timeline_submission.json` and `recordings/narration_new/manifest.json`; the intermediate raw WebM is intentionally excluded from the submission archive. The transcript is compared with the supplied synthesis text, not independent ASR. Capture and mux scripts: `scripts/demo_recording.mjs` and `scripts/mux_demo_audio.py`.

## AI-assisted development

Arena.ai Agent Mode was used as the AI-assisted development tool during this
completion pass. The agent reviewed the assignment and local acceptance matrix,
inspected the backend/frontend contracts, implemented targeted fixes, added
regression tests, ran the project suites, and reconciled the documentation with
measured results.

| Stage | AI-assisted work in this completion pass | Verification |
|------|-------------------------------------------|--------------|
| Code review | Traced patrol start/stream contracts, token scope, frame image authorization, account cleanup, and logout revocation. | Backend pytest and current browser journey |
| Implementation | Fixed the streaming response import, stopped telemetry workers before account deletion, guarded empty-session timeline requests, gated Stop on active sessions, and made UI logout revoke server tokens. | Backend/frontend regression coverage; ten-scene recorder verified patrol lifecycle and logout/protected-route flow; separate browser check verified revoked-token replay is denied |
| Testing | Added tests for session-clock UTC parsing, timestamp formatting, credential-empty sign-in, logout success/outage fallback, plus audit-fix regressions for FTS precedence, ISO-8601 filters, per-(IP,email) rate limits and stale-session reconciliation. | Current reruns: 94 pytest, 49 API smoke, 28 Vitest, 55 browser E2E, 20 responsive checks, and production build passed; ten-scene recording and full Chromium media playback also completed. |
| Documentation | Compared README/spec/report claims with test status and the corrected, scale-isolated benchmark. | Updated screenplay, cue map, README, QA summary, and final report; capture and mux artifacts are listed above |

This workflow shortened code navigation and debugging, and helped turn edge cases
found during verification into reproducible tests. Existing files may predate this
completion pass; before submission, the candidate should verify the complete
project-history and personal-authorship statements against their own development
process. The applicant chose to keep this project local; no GitHub push or
collaborator invitation was made.

## Documentation

- [`SETUP.md`](SETUP.md) — local installation, demo workflow, and verification
- [`docs/feature_spec.md`](docs/feature_spec.md) — full feature specification
- [`docs/architecture.md`](docs/architecture.md) — system architecture & data flow
- [`docs/design_reference.md`](docs/design_reference.md) — UI design language
- [`docs/model_comparison.md`](docs/model_comparison.md) — vision/agent model choices
- [`docs/testing.md`](docs/testing.md) — test suite summary
- [`reports/audit_fix_verification.md`](reports/audit_fix_verification.md) — full end-to-end audit fix pass, regression tests and verification results
- [`docs/diagrams/`](docs/diagrams/) — architecture & data-flow diagrams
- [`reports/scalability_results.txt`](reports/scalability_results.txt) — benchmark output
- [`reports/evaluation_results.txt`](reports/evaluation_results.txt) — small synthetic heuristic vision evaluation, not real-world accuracy
