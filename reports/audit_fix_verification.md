# AeroSentinel — Audit Fix & Verification Report

**Fix pass:** 31 December 2026 (after the end-to-end audit at `AeroSentinel_End_to_End_Audit_Report.md`)
**Base revision:** `35bbbed` (clone of `varshithreddyy6/AeroSentinel`)
**Scope:** all 34 issues from the audit report, plus regression coverage and documentation reconciliation.

## 1. Status summary

| Severity | Issues | Fixed | Partial / external action |
|---|---:|---:|---|
| Critical (P0) | 3 | 3 | — |
| High (P1) | 6 | 5 | 1 (Issue 8, deployment-side keep-alive) |
| Medium (P2) | 15 | 15 | — |
| Low / Polish (P3) | 10 | 9 | 1 (Issue 34, optional VLM/LLM configuration) |
| **Total** | **34** | **32** | **2** |

## 2. Issue-by-issue resolution

| # | Fix | Key files |
|---|---|---|
| 1 | `search_frames()` now treats a non-empty FTS query as authoritative, sanitizes input into quoted FTS5 phrase tokens (no operator/punctuation injection), and applies **all** structured filters inside the FTS path via `EXISTS`/predicates. Zero FTS hits return an empty set instead of leaking structured rows. | `backend/app/agent/tools.py` |
| 2 | Startup reconciliation closes stale `running`/`paused`/`interrupted` sessions as `stopped` with an end time; `/monitoring/status` normalizes legacy `interrupted`; `_user_active_session()` accepts `interrupted`; frontend `isTerminal`/`canStart`/`canStop` and `StatusDot` handle it. | `main.py`, `api/routes/monitoring.py`, `MonitoringPage.tsx`, `components/ui.tsx` |
| 3 | Analyst defaults to **All sessions**, shows an explicit scope label/notice, resets the notice on scope change, and omits `session_id` for all-session queries. | `AnalystPage.tsx` |
| 4 | `FrameScope` tracks `{scope, id}`; `loadFrames()` never mixes `video_id` and `session_id`; image upload clears `selectedVideo` and loads session-scoped frames; upload control visibility fixed. | `VideoAnalysisPage.tsx` |
| 5 | "Load more frames" paginates with the same `frameScope` as the displayed list. | `VideoAnalysisPage.tsx` |
| 6 | Patrol videos are always bundled demo assets, named `simulated-patrol (...)`, and `Video.frames_processed` is incremented per persisted frame. | `api/routes/patrol_stream.py`, `services/patrol_stream.py` |
| 7 | `TelemetrySimulator.start()` ingests the first record synchronously before returning, so `/monitoring/start` + `/monitoring/status` always shows telemetry. | `simulation/telemetry_simulator.py` |
| 8 | **Client-side mitigation:** GET/`auth/login` requests retry cold-start 502/503/504 + network failures up to 3 times with backoff, a `Retry-After`-aware error message, and a "Backend waking up…" notice in the header/sign-in shell. **Still requires deployment action:** an always-on Render plan or scheduled keep-alive ping to remove the cold start itself. | `services/api.ts`, `AppHeader.tsx`, `SignInPage.tsx` |
| 9 | Login/register limited per `(IP, email)`; a separate generous per-IP ceiling absorbs shared-proxy traffic; 429 responses carry `Retry-After: 300`. | `core/rate_limit.py`, `api/routes/auth.py` |
| 10 | Frame Explorer adds a session selector and UTC `from`/`to` `datetime-local` inputs wired into `searchParams()`. | `FrameExplorerPage.tsx` |
| 11 | Rule descriptions format observation timestamps in the configured property timezone with an explicit zone; the UI labels displayed times with the browser zone and notes that rule windows use the property zone. Evidence timestamps remain raw UTC with `observation_timezone: "UTC"` for provenance. | `services/event_correlator.py`, `utils/dates.ts`, `AlertsPage.tsx`, `EventsPage.tsx` |
| 12 | Fetch errors and action errors are separate on Alerts, Event Summaries and Video Summarization; an `ErrorBanner` for a failed mutation no longer hides the list. | three pages |
| 13 | Interval input uses `min=0.5`, `step=0.5`, `max=60`, inline validation error, and blocks invalid submits. | `VideoAnalysisPage.tsx` |
| 14 | Telemetry defaults to **All sessions** (no auto-selection). | `TelemetryPage.tsx` |
| 15 | After Reset, telemetry/tracks are explicitly labelled "Last run · historical evidence" / "Last run" instead of appearing live at T+0. | `LiveOperationsPage.tsx` |
| 16 | Mission-state steps distinguish the initial Docked node from the completed Docked node using `frame_index` / mission time; only one node is highlighted. | `LiveOperationsPage.tsx` |
| 17 | Conversation titles refresh on follow-up turns. | `agent/analyst_agent.py` |
| 18 | `sanitizeToolArguments()` strips internal `user_id` before rendering tool calls. | `AnalystPage.tsx` |
| 19 | `backend_used` is a local variable in `chat()`, so a previous LLM failure cannot mislabel a later successful answer. | `agent/analyst_agent.py` |
| 20 | Client-side password validation mirrors the server rule (8–128 chars, at least one letter and one digit), with helper text and a matching placeholder. | `SignInPage.tsx` |
| 21 | Removed the duplicated simulation-disclaimer suffix. | `MonitoringPage.tsx` |
| 22 | New `useThresholds()` hook reads `low_battery_pct` / `max_altitude_m` from `/health`; Monitoring, Telemetry, Live Ops and Mission Control use the configured value; validation notes clear when telemetry is absent. | `hooks/useThresholds.ts`, four pages |
| 23 | Header page-title map includes `/mission-control` and `/live-operations`. | `layouts/AppHeader.tsx` |
| 24 | Header status poll reduced to 1.2 s (plus immediate refresh), so pause/stop states settle promptly. | `layouts/AppHeader.tsx` |
| 25 | `PageHeader` accepts `showBack`; the Features hub hides its self-link. | `components/PageHeader.tsx`, `FeaturesPage.tsx` |
| 26 | Mission Control clock label reads "T+ elapsed from session start". | `MissionControlPage.tsx` |
| 27 | Analytics uses `ErrorBanner` for fetch failures, shows "Showing X of Y" for sessions, and the summary now returns up to 50 sessions. | `AnalyticsPage.tsx`, `api/routes/dashboard.py` |
| 28 | Delete-account failures show an `ErrorBanner`; the confirmation uses the shared `Modal` (Escape, focus management, scroll lock). | `layouts/AppHeader.tsx` |
| 29 | System page generates its API surface from the live OpenAPI schema (`49 operations from OpenAPI`), via a new `/api/openapi.json` alias reachable through the SPA proxy; `/api/docs` link and "documented snapshot" wording clarify test statuses. | `SystemPage.tsx`, `main.py` |
| 30 | Fonts self-hosted via `@fontsource/inter` and `@fontsource/sora` (Latin subsets); no external CDN `<link>`. | `frontend/index.html`, `src/main.tsx`, `package.json` |
| 31 | `Logo` is decorative (`aria-hidden`), so brand text is not announced twice. | `layouts/AppHeader.tsx` |
| 32 | Open-alert badge uses `/dashboard/summary.unacknowledged_alerts`, independent of severity/ack filters, with a fallback. | `AlertsPage.tsx` |
| 33 | Workspace routes are `React.lazy` + `Suspense`; initial JS chunk is 278.94 kB (92.93 kB gzip), Recharts is a lazy 357.05 kB chunk; no Vite size advisory. | `src/App.tsx` |
| 34 | **Requires deployment configuration**: the heuristic OpenCV provider and deterministic planner remain the offline defaults; enabling `VISION_PROVIDER=gemini` / `LLM_API_KEY` needs credentials and validation outside this fix pass. Claims in the audit report about semantic descriptions therefore remain accurate for this deployment. | `services/vision_analyzer.py`, deployment env |

Additional non-code compliance gaps from the audit (private GitHub repo, collaborator invitation, applicant-recorded voiceover, confidential-PDF destruction) require account/author actions and are unchanged.

## 3. Regression coverage added

`backend/tests/test_backend.py` gained 7 tests in three classes:

- `TestFrameSearchRegression`: non-matching query never falls back to structured rows; query respects session/location/object type; ISO-8601 `Z` and `+05:30` time filters; FTS punctuation sanitization; `_parse_dt()` normalization.
- `TestRateLimitIsolation`: 11th login for one email is 429 with `Retry-After: 300`, while a different email behind the same proxy IP is still accepted.
- `TestStaleSessionReconciliation`: a simulated worker restart closes the session as `stopped` and monitoring can be restarted immediately.

Frontend Vitest mocks were updated for the new cold-start events, session-dropdown fetch and password helper copy.

## 4. Verification results (this working tree)

| Suite | Command | Result |
|---|---|---|
| Backend pytest | `python -m pytest -q backend/tests` | **94 passed**, 1 third-party deprecation warning |
| Frontend Vitest | `npm test -- --run` (in `frontend/`) | **28 passed** across 11 files |
| TypeScript + build | `npm run build` (in `frontend/`) | **passed**; initial chunk 278.94 kB / 92.93 kB gzip; lazy Recharts chunk 357.05 kB |
| API smoke | `python scripts/smoke_test.py` | **49 passed, 0 failed** (isolated data dir) |
| Generic browser E2E | `node scripts/e2e_test.mjs` | **55 passed, 0 failed** (local API + Vite) |
| Fix-focused browser E2E | `node /home/user/audit/e2e_fixes.mjs` | all checks passed; 0 console errors, 0 HTTP ≥400, 0 failed requests |
| Responsive | responsive sections of `node scripts/e2e_test.mjs` (320–1440 px) | all overflow checks passed on the fixed build; the earlier 68-combination live audit was on the pre-fix build |

The fix-focused browser run covered: client-side password rule, registration, all 15 lazy workspace routes, header titles, OpenAPI-generated API surface, All-sessions analyst default, new frame filters, interval bounds, monitoring start + header pill settling to "Session paused", analytics session count, and "Last run" labelling after Live Operations Reset. Its disposable account was deleted (`DELETE /api/auth/account` → 204). No test accounts were left on the live deployment.
