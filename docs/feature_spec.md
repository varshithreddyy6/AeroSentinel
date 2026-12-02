# FlytBase Drone Security Analyst — Feature Specification

This document specifies the functional scope of the Drone Security Analyst
agent, the mapping of every feature to the requirements, and the acceptance
criteria used to verify each feature.

## 1. Product objective

Build a working, locally-deployable **Drone Security Analyst Agent** that:

1. Ingests drone/surveillance video and simulated telemetry.
2. Extracts and indexes frames with a real vision pipeline.
3. Detects and correlates security events across the indexed data.
4. Raises alerts from real event evaluation against configurable rules.
5. Provides an AI analyst that answers operator questions over the actual
   database with evidence.

All simulated data is explicitly labelled; no fabricated confidence scores or
experimental results.

## 2. Functional requirements

### FR-1 Landing & authentication
- A landing page introduces the product and routes to sign-in.
- Sign-in / registration with PBKDF2-hashed passwords and signed, time-limited
  tokens. Protected routes redirect to sign-in when unauthenticated.
- **Acceptance:** E2E verifies landing renders, sign-in with real credentials
  works, and protected routes are blocked after logout.

### FR-2 Hub-and-spoke navigation
- A central **Features Hub** lists all 12 features as cards.
- Each card navigates to a **real, working** feature workspace.
- Every workspace has a **"Back to Features"** control. There is **no
  permanent all-features sidebar.**
- **Acceptance:** all 12 cards are present; every card target route renders and
  functions; navigation returns to the hub.

### FR-3 Live drone monitoring (simulated)
- Start / pause / resume / stop a telemetry stream.
- Live display of battery, zone, altitude, speed, heading, flight status.
- Telemetry is explicitly labelled **SIMULATED**.
- **Acceptance:** starting a session produces live telemetry values; the
  SIMULATED label is present; stop ends the session.

### FR-4 Video ingestion & frame extraction
- Upload real video (`.mp4/.avi/.mov/.mkv/.webm`).
- OpenCV extracts frames at a configurable sampling interval (default 2 s).
- Each frame is analyzed by the vision pipeline, captioned, and indexed.
- **Acceptance:** uploading the demo video extracts >0 frames with captions and
  detected objects; frames persist in the DB.

### FR-5 Vision model selection
- A configurable vision provider: `heuristic` (default, offline, real image
  analysis) or `gemini` (requires `GEMINI_API_KEY`).
- The provider used is reported by the API (`vision_provider`).
- **Acceptance:** health and processing responses report the active provider;
  simulated scenario observations are labelled `SIMULATED` and never
  misrepresented as VLM output.

### FR-6 Frame indexing (cross-domain)
- Frames, detected objects and telemetry are indexed.
- **FTS5** full-text index over captions, object descriptions and locations,
  kept in sync via triggers.
- **Acceptance:** `/api/frames/search` returns `match_type: "fts"` results;
  searching "vehicle"/"person"/"gate" returns matching frames.

### FR-7 Event detection & correlation
- Detect events from observations: loitering, repeated vehicle, restricted
  zone, drone safety (low battery / altitude).
- Correlate observations into single events (e.g. one loitering event, not
  N incidents).
- Repeated-vehicle correlation uses a documented heuristic and is labelled
  **probable**, not confirmed.
- **Acceptance:** loading the midnight-loitering scenario yields a correlated
  loitering event; the repeated-vehicle scenario yields a *probable*
  repeated-entry event.

### FR-8 Context management
- A context manager maintains per-session context (recent telemetry, frames,
  events, alerts) for the analyst.
- **Acceptance:** the analyst's tool calls read session context from the DB.

### FR-9 Rule-based alert engine
- Alerts are generated **only** from actual events evaluated against rules
  (loitering threshold, restricted zones, high-risk window, low battery, max
  altitude, repeated-vehicle window).
- Every alert links to its event + the rule that fired.
- **Acceptance:** no alert exists without a linked event and rule; alerts can be
  acknowledged.

### FR-10 AI analyst agent
- Natural-language questions answered over the database via tools (FTS search,
  events, alerts, telemetry, summaries).
- Tool calls are shown for transparency.
- When evidence is missing, the analyst states that it is missing — it does not
  fabricate.
- **Acceptance:** asking "which alerts were raised" returns an evidence-backed
  answer; the UI shows the tool calls used.

### FR-11 Video / session summarization
- Generate a structured summary of a session: frames processed, event counts,
  alert count, min battery, max altitude.
- **Acceptance:** `POST /api/analyst/summarize` returns the evidence block.

### FR-12 Follow-up questions
- Conversations persist; the analyst retains conversation history for
  follow-up questions.
- **Acceptance:** `/api/analyst/conversations` lists conversations; detail
  returns message history.

### FR-13 Demo scenarios
- Five deterministic scenarios (A–E) that exercise the full pipeline without a
  physical drone, each with a documented expected outcome.
- **Acceptance:** each scenario loads (201) and produces the expected
  events/alerts.

### FR-14 Analytics & system info
- Analytics dashboard: stat cards, object distribution, recent alerts,
  sessions table.
- System page: health, active config, test-suite status, API surface.
- **Acceptance:** pages render with live data.

## 3. Non-functional requirements

| Area | Requirement |
|------|-------------|
| Persistence | All records DB-backed, survive restart |
| Honesty | Simulated data labelled; no fabricated confidences/results |
| Security | Password hashing (PBKDF2), signed tokens, auth on all data routes |
| Performance | FTS5 search < 20ms p95 at 25k frames (measured: ~14ms p95) |
| Deployment | Local, self-contained; modular monolith; no vector DB required |

## 4. Feature-to-code mapping

| Feature | Frontend page | Backend endpoints |
|---------|--------------|-------------------|
| Live Drone Monitoring | `MonitoringPage.tsx` | `/api/monitoring/*` |
| Video Analysis | `VideoAnalysisPage.tsx` | `/api/videos/*` |
| Telemetry Dashboard | `TelemetryPage.tsx` | `/api/telemetry/*`, `/api/monitoring/status` |
| Event Detection | `EventsPage.tsx` | `/api/events/*` |
| Event Summaries | `EventSummariesPage.tsx` | `/api/events/{id}/summary` |
| Security Alerts | `AlertsPage.tsx` | `/api/alerts/*` |
| Frame Explorer | `FrameExplorerPage.tsx` | `/api/frames/search` |
| AI Security Analyst | `AnalystPage.tsx` | `/api/analyst/chat`, `/conversations` |
| Video Summaries | `SummariesPage.tsx` | `/api/analyst/summarize` |
| Demo Scenarios | `DemoScenariosPage.tsx` | `/api/videos/simulate` |
| System Analytics | `AnalyticsPage.tsx` | `/api/dashboard/summary` |
| System Info | `SystemPage.tsx` | `/api/health`, OpenAPI |
