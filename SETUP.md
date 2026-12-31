# AeroSentinel — Local Setup & Verification

This guide covers a clean local setup for the Drone Security Analyst prototype.
The project does **not** require a physical drone, a Gemini key, or an LLM API
key. Telemetry and demo scenarios are simulated and labelled as such.

## 1. Prerequisites

| Tool | Minimum / tested |
|---|---|
| Python | 3.10+ (verified with 3.13) |
| Node.js | 20.19+ (verified with 20.20.2) |
| npm | 10+ |
| Chromium | Needed only for Playwright E2E tests |

## 2. Install dependencies

Run these from the project root.

### Backend

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r backend/requirements.txt
```

On Windows PowerShell, use `py -m venv .venv`, then activate with
`.\.venv\Scripts\Activate.ps1`.

### Frontend

```bash
cd frontend
npm install
cd ..
```

The repository intentionally does not depend on a checked-in `node_modules`
directory; `npm install` is required on a fresh checkout.

### Browser tests (optional)

The Playwright package is a root-level dev dependency:

```bash
npm install
npx playwright install chromium
```

On Linux, if Chromium reports missing system libraries, install its OS
requirements with `npx playwright install --with-deps chromium` (this may need
administrator privileges).

## 3. Run the application

Open two terminals in the project root and activate `.venv` in the backend
terminal.

**Terminal 1 — API**

```bash
source .venv/bin/activate
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

The API initializes SQLite/FTS5 on first startup. No account or predictable
password is seeded; create a local account through the sign-in page's
**Register** mode. The default database is `data/database/drone_security.db`.

**Terminal 2 — Web app**

```bash
cd frontend
npm run dev -- --host 0.0.0.0 --port 5173
```

Open `http://localhost:5173`. The frontend proxies `/api` requests to the
backend on port 8000.

Registration creates an account in the local SQLite database. Use a unique
password and do not reuse personal credentials for test recordings or shared
installations.

## 4. Suggested workflow

1. Sign in and open **Live Drone Monitoring**. Start, pause, resume, and stop a
   labelled simulated telemetry session.
2. Open **Demo Scenarios** and load `midnight_loitering`, `repeated_vehicle`,
   `restricted_zone`, or `drone_safety` to create deterministic, reproducible
   evidence and alerts.
3. Open **Video Analysis** and upload `data/demo_videos/yard_surveillance.mp4`
   (or another supported clip). OpenCV extracts sampled frames and the
   configured vision provider analyzes them.
4. Use **Frame Explorer** to search captions, object descriptions, and locations
   through SQLite FTS5. Open a frame to inspect its stored image and metadata.
5. Review **Events**, **Security Alerts**, and **Summaries**, then ask the
   **AI Security Analyst** a question. The default analyst is deterministic and
   database-grounded; optional LLM mode requires an API key.
6. For the simulated patrol replay, start a monitoring session, open **Live
   Operations**, select the session, and run the patrol. **Mission Control**
   displays replay frames, timeline, telemetry, and events.

All telemetry and patrol replay content is simulated or prerecorded. The
prototype is not connected to a real drone or live surveillance camera.

## 5. Run verification

From the project root with `.venv` active:

```bash
python -m pytest backend/tests/ -vv
python scripts/smoke_test.py
```

Frontend unit tests and a production typecheck/build:

```bash
cd frontend
npm test -- --reporter=verbose
npm run build
cd ..
```

Playwright E2E requires both servers to be running on ports 8000 and 5173 and
Chromium installed:

```bash
node scripts/e2e_test.mjs
```

The E2E test writes screenshots into `recordings/screenshots/`.

To regenerate the PDF report (the ReportLab dependency is included in
`backend/requirements.txt`), run from the project root with `.venv` active:

```bash
python scripts/generate_report.py
```

Latest direct verification on the current working tree (rerun for this submission):

- Backend pytest: **94 passed**, with one third-party OpenTelemetry deprecation warning.
- Frontend Vitest: **28 passed** across 11 files.
- API smoke: **49 passed, 0 failed** using an isolated data directory.
- Generic browser E2E: **55 passed, 0 failed**.
- TypeScript and production build: succeeded; route-level code splitting keeps the initial chunk at 278.94 kB (92.93 kB gzip), with charting code lazy-loaded; no size advisory.
- Responsive audit: **20/20** combinations passed (five routes at 375, 768, 1024, and 1440 px), without horizontal overflow.
- The disposable-account recorder completed ten route-verified scenes, patrol controls, alert acknowledgement, logout/revocation, protected-route denial, and public landing close. The final narrated MP4 completed native Chromium playback at 1.0×: 474.895 s, 1280×800, 11,872 frames, zero dropped, no media/page errors. WebAudio energy was observed in all ten cue ranges; no subjective voice review, independent ASR, or A/V-sync verdict is claimed.

Logs are in `validation-logs/submission/`; test databases and inspection screenshots are excluded from the submission archive.

The corrected, per-scale benchmark is in `reports/scalability_results.txt`; at
25,000 frames it measured search p50 10.202 ms / p95 23.008 ms, insert
throughput 104.2 frames/s, and dashboard p50 0.404 ms. Each read scale verifies
the exact frame row count. This meets the formal <50 ms target but exceeds the
separate 20 ms audit threshold. Results vary with hardware and process load; see
the report and archived historical results.

## 6. Optional configuration

The local defaults work without `.env`. `.env.example` is a backend reference
file and is not auto-loaded. To use it, copy it to `.env`, edit the values, and
start Uvicorn from `backend/` with `--env-file ../.env` (for example, append
that flag to the API command above). Alternatively, export the variables in the
shell before starting the backend. Never commit secrets.

The Vite proxy defaults to `http://127.0.0.1:8000`. If you need a different
backend target, set `VITE_API_TARGET` in the frontend process environment before
running `npm run dev`; the root `.env.example` is not read by Vite.

| Variable | Purpose |
|---|---|
| `VISION_PROVIDER=heuristic` | Default offline OpenCV image analysis; not a trained semantic VLM |
| `VISION_PROVIDER=gemini` and `GEMINI_API_KEY` | Optional Gemini vision analysis; requires network/API access |
| `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` | Optional LangChain ReAct agent backed by an OpenAI-compatible API; without a key, the deterministic planner is used |
| `PROPERTY_TIMEZONE` | Local timezone for time-of-day alert rules (default: `Asia/Kolkata`) |
| `RESTRICTED_ZONES` | Comma-separated restricted-zone names |
| `LOW_BATTERY_THRESHOLD_PCT`, `MAX_DRONE_ALTITUDE_M` | Safety rule thresholds |

The default `SECRET_KEY` is for local development only. Set a strong secret
before any non-local use; production mode refuses the development default.

## 7. Troubleshooting & cleanup

- **`ModuleNotFoundError` in the backend:** activate `.venv` and reinstall
  `backend/requirements.txt`.
- **Frontend cannot reach the API:** start the backend on port 8000 first and
  verify the Vite `/api` proxy in `frontend/vite.config.ts`.
- **Port already in use:** stop the conflicting process or use the separate
  server commands with alternate ports and matching proxy configuration.
- **No bundled video:** confirm `data/demo_videos/yard_surveillance.mp4` exists;
  this clip is used by smoke/E2E tests and simulated patrol defaults.
- **Reset local demo data:** stop the servers and back up any records you need
  before deleting `data/database/drone_security.db*` and generated
  `data/frames/` or `data/videos/`. The schema is recreated at next startup;
  accounts and analysis records are not. Keep `data/demo_videos/` intact.

## 8. Project structure

```text
backend/       FastAPI routes, services, LangChain tools, database, pytest suite
frontend/      React + TypeScript application and Vitest suite
data/          SQLite DB, bundled demo media, runtime videos and frame evidence
docs/          Feature spec, architecture, model comparison, testing guide
scripts/       Smoke, E2E, evaluation, scalability, and report-generation scripts
reports/       PDF report and measured experiment outputs
recordings/    Screen recording and Playwright screenshots
validation-logs/ fresh test/build/E2E logs for this completion pass
```
