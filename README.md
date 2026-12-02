# FlytBase Drone Security Analyst Agent

A full-stack **Drone Security Analyst** application that turns drone/surveillance
footage into an evidence-backed security intelligence workflow: live telemetry
monitoring, real video frame extraction with OpenCV, a configurable vision
pipeline, event detection & correlation, rule-based alerting, a LangChain-style
AI analyst that answers questions over the actual database, and cross-domain
frame indexing with SQLite FTS5.

Built as a self-contained, locally-deployable product under the **AeroSentinel**
brand, with a polished UI that faithfully replicates the Jocata fintech design
language (colour palette, typography, layout and hierarchy — applied as an
original adaptation, no proprietary branding or assets copied).

---

## Highlights

- **Real video processing** — frames are extracted from uploaded video with
  OpenCV (`cv2`) at a configurable sampling interval, then analyzed by a real
  vision pipeline. The default **heuristic** provider performs genuine image
  analysis (colour segmentation, blob detection, motion/edge statistics)
  fully offline. A **Gemini** vision provider can be enabled with a key.
- **Simulated scenarios, clearly labelled** — five deterministic demo scenarios
  (normal activity, repeated vehicle, midnight loitering, restricted zone,
  drone safety) drive the full pipeline without a physical drone. Every
  simulated observation is explicitly labelled `SIMULATED`.
- **Evidence-backed AI analyst** — the analyst answers questions by querying the
  database through tools (FTS search, events, alerts, telemetry). It never
  fabricates historical observations; when evidence is missing it says so.
- **Cross-domain indexing** — frames, detected objects and telemetry are indexed
  in SQLite with an **FTS5** full-text index over captions, object descriptions
  and locations, kept in sync via triggers.
- **Rule-based alerts** — every alert is generated from an actual detected event
  evaluated against a configured rule (loitering, restricted zone, repeated
  vehicle, low battery, altitude). Alerts link to observations + the rule that
  fired; nothing is hardcoded.
- **Persistence** — all frames, events, alerts, conversations and telemetry live
  in SQLite and survive application restarts (not in-memory).

## Tech stack

| Layer | Technology |
|-------|-----------|
| Frontend | React + TypeScript + Vite + Tailwind CSS + shadcn-style UI + React Router + TanStack Query + Recharts + Lucide |
| Backend | FastAPI + Pydantic + SQLAlchemy |
| AI | OpenCV + vision model (heuristic / Gemini) + LangChain-style analyst agent |
| Database | SQLite + FTS5 |
| Testing | pytest (backend), Vitest + React Testing Library (frontend), Playwright (E2E) |

## Quick start

### Prerequisites
- Python 3.10+ with the backend dependencies
- Node.js 18+ for the frontend

### Backend
```bash
cd backend
pip install -r requirements.txt   # (or the dependencies listed in pyproject)
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
The backend creates the SQLite database and FTS5 index automatically at
`data/database/drone_security.db` on first start.

### Frontend
```bash
cd frontend
npm install
npm run dev
```
The Vite dev server runs on `http://localhost:5173` and proxies `/api` to the
backend on port 8000.

### Demo credentials
A demo user is seeded on first run:
- **Email:** `demo@flytbase.dev`
- **Password:** `password123`

## Navigation model

The app follows a **hub-and-spoke** navigation flow (no permanent all-features
sidebar):

```
Landing → Sign in → Central Features Hub → Individual Feature Workspace
                            ↑                              ↓
                            └──── "Back to Features" ─────┘
```

From the Features Hub you enter any of the 12 feature workspaces; each has a
"Back to Features" control to return to the hub and pick another feature.

## The 12 features

| # | Feature | What it does |
|---|---------|--------------|
| 1 | **Live Drone Monitoring** | Start/pause/stop a simulated telemetry stream with live battery, zone, altitude, heading. Labelled SIMULATED. |
| 2 | **Video Analysis** | Upload real video; OpenCV extracts frames at a configurable interval; the vision pipeline analyzes and indexes them. |
| 3 | **Telemetry Dashboard** | Inspect the simulated telemetry stream and drone state. |
| 4 | **Event Detection** | View detected & correlated events (loitering, repeated vehicle, restricted zone, safety) with evidence. |
| 5 | **Event Summaries** | Per-event evidence summaries. |
| 6 | **Security Alerts** | Rule-based alerts generated from real events; acknowledge and filter. |
| 7 | **Frame Explorer** | Full-text (FTS5) + structured search across all indexed frames; frame detail modal. |
| 8 | **AI Security Analyst** | Ask questions over the monitoring data; tool-call transparency; conversation history. |
| 9 | **Video Summaries** | Generate a session summary with evidence stats from `/analyst/summarize`. |
| 10 | **Demo Scenarios** | Load the five deterministic scenarios and observe expected outcomes. |
| 11 | **System Analytics** | Dashboard with stat cards, object distribution chart, recent alerts, sessions table. |
| 12 | **System Info** | Health, active configuration, API surface. |

## API surface

35 endpoints under `/api` (see `/api/health` and the OpenAPI docs at
`/docs`). Key groups:

- `/api/auth/*` — register, login, logout, me
- `/api/monitoring/*` — start/pause/resume/stop, sessions, status
- `/api/videos/*` — upload, upload-image, process, simulate, list, status
- `/api/frames/*` — list, detail, **search (FTS5)**, image
- `/api/events/*` — list, detail, summary
- `/api/alerts/*` — list, detail, acknowledge
- `/api/telemetry/*` — query telemetry
- `/api/analyst/*` — chat, summarize, conversations
- `/api/dashboard/summary`

## Testing

| Suite | Command | Result |
|-------|---------|--------|
| Backend smoke | `python3 scripts/smoke_test.py` | 48 passed, 0 failed |
| Backend pytest | `python3 -m pytest tests/ -v` | 33 passed, 0 failed |
| Frontend unit | `npx vitest run` (in frontend/) | 9 passed, 0 failed |
| E2E (Playwright) | `node scripts/e2e_test.mjs` | 14 passed, 0 failed |
| TypeScript | `npx tsc -b` (in frontend/) | clean |
| Production build | `npm run build` (in frontend/) | succeeds |

See [`docs/testing.md`](docs/testing.md) for details and the bugs found & fixed
during testing.

## Scalability

A real benchmark (see [`reports/scalability_results.txt`](reports/scalability_results.txt)):

| Scale | Insert throughput | FTS5 search p50/p95 |
|-------|------------------|---------------------|
| 1,000 frames | 2,033 fps | 7.6 / 15.3 ms |
| 5,000 frames | 822 fps | 7.4 / 14.4 ms |
| 10,000 frames | 312 fps | 7.4 / 14.5 ms |
| 25,000 frames | 140 fps | 7.4 / 14.0 ms |

FTS5 search latency stays flat with scale (inverted index); insert throughput
decreases because every frame insert maintains the FTS5 index via triggers.
Dashboard aggregation stays under 1 ms at all scales.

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
- **Local deployment.** SQLite + a single FastAPI process is the intended
  deployment. For heavy multi-user production workloads, move to PostgreSQL
  and a real vision model (documented in `docs/architecture.md`).

## Demo video (screen recording + voiceover)

A complete screen recording with synchronized, professional voiceover is provided:

- **`recordings/AeroSentinel_Demo.mp4`** — a comprehensive guided walkthrough
  (1440×900, video + audio, ~5 min 32 s), split roughly 80% demo and 20% process,
  with synchronized narration covering every major page, feature, and workflow. The
  voiceover is natural, well-structured, and synchronized to the on-screen actions,
  covering the entire video with no gaps.

### Video timeline

| Time | Section |
|------|---------|
| 0:00 | Development process — problem breakdown, AI prompts, architecture, indexing, testing |
| 0:52 | Introduction — landing page walkthrough and project overview |
| 1:20 | Login and authentication (demo account sign-in) |
| 1:36 | Features hub — all 12 core capabilities |
| 2:06 | Live drone monitoring — real-time telemetry streaming |
| 2:30 | Demo scenarios — loading realistic security events |
| 3:00 | Video analysis — upload, OpenCV frame extraction, detection |
| 3:16 | Frame explorer — FTS5 full-text search by object |
| 3:33 | Security alerts — ranked alert list |
| 3:54 | AI security analyst — context-aware Q&A |
| 4:06 | Scalability benchmark — indexing performance across data sizes |
| 4:33 | Video summarization — generated summaries |
| 4:42 | Analytics — aggregate metrics |
| 4:52 | System info — backend health & configuration |
| 5:03 | Events & event summaries — historical context |
| 5:16 | Logout and conclusion |

The recording script is `scripts/demo_recording.mjs` (Playwright video recording).
The process and scalability pages are `frontend/public/process.html` and
`frontend/public/scalability.html`.
Demo credentials: `demo@flytbase.dev` / `password123` (auto-seeded on first run).

## AI-assisted development

This project was developed with AI-assisted tooling throughout, as required by the
assignment:

| Tool | Role | What it produced / helped with |
|------|------|-------------------------------|
| **AI coding assistant** (agent mode) | Full implementation | Generated the backend service layer (vision analyzer, event correlator, alert engine, context manager, video summarizer) and the FastAPI route layer. |
| **AI coding assistant** | Frontend | Generated the React page components, the API service layer, and the Tailwind design system. |
| **AI coding assistant** | Architecture | Proposed and validated the modular-monolith architecture, the vision-provider abstraction (heuristic / Gemini), and the FTS5 indexing design. |
| **AI coding assistant** | Testing | Authored the pytest, Vitest and Playwright suites; assisted in diagnosing and fixing the four E2E/integration bugs (see `docs/testing.md`). |
| **AI coding assistant** | QA/debugging | Inspected the codebase for the `datetime.utcnow()` deprecation warnings, the hardcoded monitoring-status pill, and the deprecated FastAPI `on_event` hook — all fixed in this pass. |

**Customizations made to AI-generated code:** the AI generated the structural
skeletons and logic for each component; the prompts, the domain rules (loitering /
restricted-zone / repeated-vehicle correlation heuristics), the FTS5 trigger setup,
and the Jocata-inspired design tokens were authored and tuned by hand. No AI output
was used verbatim without review, testing, and integration into the working system.

AI tools expedited development by rapidly producing boilerplate (routing, CRUD,
data-access layers), suggesting the SQLite FTS5 trigger-sync approach for frame
indexing, and accelerating the test-writing and debugging cycles.

## Developer

**VARSHITH REDDY**
[varshithreddyy6@gmail.com](mailto:varshithreddyy6@gmail.com)

## Documentation

- [`docs/feature_spec.md`](docs/feature_spec.md) — full feature specification
- [`docs/architecture.md`](docs/architecture.md) — system architecture & data flow
- [`docs/design_reference.md`](docs/design_reference.md) — UI design language
- [`docs/model_comparison.md`](docs/model_comparison.md) — vision/agent model choices
- [`docs/testing.md`](docs/testing.md) — test suite summary
- [`docs/diagrams/`](docs/diagrams/) — architecture & data-flow diagrams
- [`reports/scalability_results.txt`](reports/scalability_results.txt) — benchmark output
