# AeroSentinel Drone Security Analyst — Architecture

## 1. Design philosophy

A **well-organized modular monolith**. All capabilities run from a single
FastAPI process backed by SQLite. This keeps the deployment local, simple and
inspectable while still separating concerns cleanly into modules. There is no
distributed architecture and no vector database — SQLite FTS5 indexes frame
captions, object descriptions and locations; telemetry is stored and queried
separately by session/time, then correlated with frame timestamps.

## 2. High-level architecture

```
┌──────────────────────────────────────────────────────────────┐
│                         BROWSER (React SPA)                     │
│  React + TypeScript + Vite + Tailwind + React Router             │
│  Hub-and-spoke navigation: Landing → SignIn → Features Hub      │
│                          → Feature Workspace → Back to Hub      │
└───────────────┬──────────────────────────────────────────────┘
                │ /api/*  (Vite dev proxy → backend)
┌───────────────▼──────────────────────────────────────────────┐
│                    FASTAPI APP (single process)                 │
│                                                               │
│  API layer (routers)                                          │
│   auth · dashboard · monitoring · patrol · patrol-stream      │
│   videos · frames · events · alerts · telemetry · analyst     │
│                                                               │
│  Service layer                                               │
│   video_processor · vision_analyzer · event_correlator       │
│   alert_engine · context_manager · event_summary ·            │
│   video_summarizer                                            │
│                                                               │
│  Agent layer                                                 │
│   LangChain ReAct agent (optional LLM) + deterministic fallback │
│   tools: FTS search · events · alerts · telemetry · summary   │
│                                                               │
│  Simulation layer                                            │
│   telemetry_simulator (threaded, pause/stop/resume)          │
│   scenarios (deterministic demo fixtures)                    │
└───────────────┬──────────────────────────────────────────────┘
                │ SQLAlchemy ORM
┌───────────────▼──────────────────────────────────────────────┐
│                    SQLITE (WAL mode)                          │
│  11 ORM tables + frames_fts (FTS5) + sync triggers           │
└──────────────────────────────────────────────────────────────┘
                │
┌───────────────▼──────────────────────────────────────────────┐
│  Filesystem: data/videos · data/frames · data/demo_scenarios │
└──────────────────────────────────────────────────────────────┘
```

## 3. Module breakdown

### 3.1 Backend (`backend/app/`)

| Module | Responsibility |
|--------|---------------|
| `core/config.py` | Environment-driven settings (DB, vision provider, rules, limits) |
| `core/security.py` | PBKDF2 password hashing, itsdangerous timed tokens |
| `core/deps.py` | Auth dependency (`get_current_user`) |
| `database/models.py` | 11 ORM models: User, MonitoringSession, Video, Frame, DetectedObject, ObjectTrack, Event, Alert, Telemetry, AgentConversation, AgentMessage |
| `database/init_db.py` | Table + FTS5 index + sync triggers + indexes |
| `database/db.py` | Engine, session, `get_db` |
| `api/routes/*` | 11 routers (49 API operations in OpenAPI) |
| `services/video_processor.py` | Upload, frame extraction (OpenCV), persistence, correlation |
| `services/vision_analyzer.py` | Vision providers: HeuristicVision (default) + GeminiVision |
| `services/event_correlator.py` | Observation → correlated events |
| `services/alert_engine.py` | Event → rule evaluation → alerts |
| `services/context_manager.py` | Per-session context for the analyst |
| `services/event_summary.py` / `video_summarizer.py` | Evidence summaries |
| `agent/langchain_agent.py` | Real LangChain tools and ReAct agent when an LLM key is configured; database-grounded deterministic planner fallback |
| `agent/tools.py` | DB-backed tools (FTS search, events, alerts, telemetry, summary) |
| `agent/prompts.py` | Analyst system prompt |
| `simulation/telemetry_simulator.py` | Threaded telemetry stream (start/pause/resume/stop) |
| `simulation/scenarios.py` | 5 deterministic scenario fixtures |

### 3.2 Frontend (`frontend/src/`)

| Area | Responsibility |
|------|---------------|
| `services/api.ts` | Axios client, auth interceptor, `frameImageUrl()` |
| `contexts/AuthContext.tsx` | Auth state, token storage, 401 redirect |
| `components/ui.tsx`, `PageHeader`, `ProtectedRoute`, `layouts/AppHeader` | UI primitives & navigation |
| `features.ts` | 14 feature definitions in 4 categories |
| `App.tsx` | Routing, protected workspace layout, catch-all |
| `pages/*` | 14 feature pages |
| `hooks/useAsync.ts` | Data fetching hook |

## 4. Key data flows

### 4.1 Video → frames → index
```
Upload video → save to data/videos → process
  → OpenCV reads frames at sample_interval
  → vision_analyzer.analyze(frame) → caption + objects
  → persist Frame + DetectedObject rows
  → FTS5 trigger indexes caption + object descriptions + location
  → event_correlator correlates objects → events → alert_engine → alerts
```

### 4.2 Live monitoring (simulated)
```
POST /monitoring/start → telemetry_simulator starts a background thread
  → thread emits Telemetry rows every SIMULATION_INTERVAL_SECONDS
  → safety evaluation → events + alerts on threshold breaches
GET /monitoring/status → latest telemetry + active flag
```

### 4.3 Analyst question
```
POST /analyst/chat → LangChain ReAct agent when an LLM key is configured;
                      otherwise the deterministic planner is used
  → request-scoped DB tools read Frame/Event/Alert/Telemetry tables
  → answer + tool_calls + evidence returned; default planner reports missing data
  → hosted LLM prose should be reviewed against evidence
  → conversation + messages persisted for follow-ups
```

### 4.4 Frame search (FTS5)
```
GET /frames/search?query=vehicle
  → search_frames tool → SQL: frames_fts MATCH :q
  → JOIN frames on rowid → return frame summaries with match_type "fts"
```

## 5. Data model (tables)

- **User** — id, email, password_hash, salt
- **MonitoringSession** — id, name, drone_id, status, start/end_time
- **Video** — id, session_id, filename, duration, processing_status, sample_interval
- **Frame** — id, video_id, session_id, frame_number, timestamp, image_path, caption, location, altitude, metadata
- **DetectedObject** — id, frame_id, category, description, attributes, correlation_id
- **ObjectTrack** — id, session_id, video_id, track_id, category, first/last seen, frame references, matching provenance
- **Event** — id, session_id, category, start/end_time, location, description, severity, evidence, status
- **Alert** — id, event_id, session_id, category, severity, message, evidence, acknowledged
- **Telemetry** — id, session_id, timestamp, zone, lat/lon, altitude, speed, heading, battery, flight_status, is_simulated
- **AgentConversation / AgentMessage** — analyst conversation history

**FTS5 index (`frames_fts`)**: columns `frame_id (UNINDEXED)`, `caption`,
`object_descriptions`, `location`, `timestamp_text`, tokenized with
`porter unicode61`. Synced by `AFTER INSERT/UPDATE/DELETE` triggers on
`frames` and `detected_objects`.

## 6. Vision pipeline

Three providers behind one interface (`get_vision_analyzer`):

- **HeuristicVision (default)** — real offline analysis: HSV colour
  segmentation, largest-blob detection, brightness/edge statistics. Produces
  colour/shape-based captions. Honest about being heuristic.
- **GeminiVision** — calls the Gemini vision API when `GEMINI_API_KEY` is set.
  On error it raises `VisionProviderError` (it does not silently fall back to
  heuristic, so failures are surfaced rather than masked). Any returned
  confidence field is model-reported and uncalibrated.
- **SimulatedVision** — returns scripted, explicitly labelled observations for
  deterministic demo scenarios; it is not used as genuine model output.

## 7. Alert rules (configurable)

| Rule | Trigger | Config |
|------|---------|--------|
| Loitering | object persists beyond threshold | `LOITERING_THRESHOLD_SECONDS` |
| Restricted zone | object in restricted zone | `RESTRICTED_ZONES` |
| Repeated vehicle | same vehicle (probable) in window | `REPEATED_VEHICLE_WINDOW_MINUTES` |
| High-risk window | activity in 22:00–06:00 | `HIGH_RISK_WINDOW` |
| Low battery | battery < threshold | `LOW_BATTERY_THRESHOLD_PCT` |
| Altitude | altitude > max | `MAX_DRONE_ALTITUDE_M` |

## 8. Scaling path

The monolith is intentionally simple. Documented scaling path (not required
for the local deployment):

1. **Move SQLite → PostgreSQL** for concurrent writers and larger data.
2. **Move frame images to object storage** (S3/MinIO) with the DB storing
   keys instead of paths.
3. **Add a real vision model** (e.g. a fine-tuned detection model or a VLM)
   behind the existing provider interface.
4. **Horizontally scale** the FastAPI workers behind a load balancer; the
   analyst agent's tool layer is stateless (all state is in the DB).
5. **FTS5 → PostgreSQL full-text** (`tsvector`/`tsquery`) preserving the same
   query interface.

## 9. Security

- PBKDF2-HMAC-SHA256 password hashing with per-user salt.
- itsdangerous signed, time-limited tokens (7-day default).
- All data endpoints require authentication.
- Frame image serving accepts the token as a query param (browsers cannot send
  headers on `<img>`); the token is validated explicitly.
- CORS restricted to the dev origins (configurable).
