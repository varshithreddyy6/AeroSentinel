# AeroSentinel — Feature Comparison with Reference App

**Date:** 2026-12-02
**AeroSentinel commit:** `9a39336` (baseline for comparison)
**Reference app:** `klein-climbing-conf-interview.trycloudflare.com` — **NOT ACCESSIBLE**
  (Cloudflare tunnel expired; DNS does not resolve; no archived version found)

**Audit note:** The reference app could not be reached for direct testing. The
comparison below is based on the prior review's documented observations of the
reference app's sections (Live, Incidents, Index, Tracks, Analyst, Footage, System)
and the reference app's own README/description found via web search. All reference
behavior is marked as **not independently verified** since the app was inaccessible.

## Feature Comparison Table

> Verification counts below reflect this submission rerun: 94 backend tests, 49 API smoke checks, 28 frontend tests, 55 generic browser E2E checks, a successful production build with route-level code splitting, and 20 responsive route/viewport checks. The ten-scene narrated recorder and full Chromium media playback also completed.

| Capability | In AeroSentinel? | Reference behavior verified? | Gap | Implementation plan | Acceptance test |
|---|---|---|---|---|---|
| **Live patrol simulation** | ✅ Yes — MonitoringPage start/pause/resume/stop; LiveOperationsPage MJPEG stream with mission state machine | Not verified (app down) | None | Test existing UI Start → patrol → pause → resume → stop → recovery flow | Updated ten-scene recorder: Pause freeze, Resume, Stop and Reset responses passed; generic browser E2E: 55 passed, 0 failed |
| **Incidents / Alerts** | ✅ Yes — AlertsPage, EventsPage, EventSummariesPage with acknowledge | Not verified | **Closed** — 30-minute cooldown refreshes a recent, unacknowledged alert for the same event rule + location within the same monitoring session | `ALERT_COOLDOWN_MINUTES = 30`; cooldown match refreshes the existing alert evidence rather than creating a duplicate | Backend test creates two same-rule/location events and verifies one refreshed alert; a separate test ensures distinct drone-safety rules do not suppress one another |
| **Recommended actions on alerts** | ✅ Yes — all six alert rules include a recommended action in evidence; AlertsPage renders it on cards and in the detail modal | Not verified (described in reference README) | **Closed** | `recommended_action` added to every `ALERT_RULES` entry and surfaced in AlertsPage | Backend tests verify stored actions; the current ten-scene recorder reviewed alert details and persisted card acknowledgement |
| **Index / Frame search** | ✅ Yes — FrameExplorerPage with FTS5 full-text search, structured filters (time, object, location) | Not verified | None | Test existing FTS5 search + structured query | Current backend pytest (87 passed); updated recorder returned three search results and opened stored image detail |
| **Tracks / Object context** | ✅ Yes — ObjectTrack model, tracks shown in LiveOperationsPage | Not verified | Cross-session memory: reference tracks "vehicle visits" across whole timeline; AeroSentinel ObjectTrack is per-session only (explicitly documented) | Evaluate: cross-session identity is not claimed (would require re-identification); per-session tracks are sufficient for assignment scope | Document honestly; no implementation |
| **Analyst follow-up Q&A** | ✅ Yes — AnalystPage with 8 database tools; deterministic evidence-grounded planner by default, optional LangChain ReAct LLM | Not verified | None | Test existing analyst flow with FTS5, events, alerts, telemetry tools | Current backend pytest (87 passed); updated recorder exercised low-battery recommendation and session recap |
| **Footage / Video analysis** | ✅ Yes — VideoAnalysisPage upload + frame extraction + vision analysis | Not verified | None | Test existing upload → extract → analyze → view frames flow | Current ten-scene recorder uploaded the bundled clip, processed frames, and displayed stored frame images; generic browser E2E: 55 passed, 0 failed |
| **Telemetry** | ✅ Yes — TelemetryPage, synchronized telemetry in patrol stream | Not verified | None | Test existing telemetry display | Current ten-scene recorder started, paused, resumed and stopped a simulated session; backend pytest current (87 passed); API smoke: 49 passed, 0 failed |
| **Patrol replay** | ✅ Yes — MissionControlPage with timeline, playback controls, frame navigation | Not verified | None | Test existing replay with session select → timeline → play/pause/seek | Current ten-scene recorder verified the selected session, first-frame T+0, timeline, and telemetry-aligned frame; generic browser E2E: 55 passed, 0 failed |
| **Summaries** | ✅ Yes — SummariesPage, EventSummariesPage, video summarizer | Not verified | None | Test existing summary generation | Current ten-scene recorder generated and reviewed the selected-session summary; API smoke: 49 passed, 0 failed |
| **Provider status** | ✅ Yes — SystemPage shows vision_provider, agent model status | Not verified | None | Verify SystemPage displays provider correctly | Current Vitest suite (28 passed); no SystemPage browser check in the latest demo journey |
| **Text frame injection** | ✅ Yes — authenticated `POST /api/videos/inject-frame` accepts description, session, location, optional timestamp/video; writes a labelled placeholder frame and runs event/alert correlation | Not verified (described in reference README as "typed frame descriptions for testing emergencies") | **Closed** | Validated request schema; ownership checks; text-injection/simulated metadata; event, alert, and FTS indexing pipeline | Backend acceptance test injects a person into the restricted `garage` zone, verifies frame/event/alert/action metadata, then finds the phrase through FTS search |
| **Multi-clip context** | ❌ No — single-session scope | Not verified | **GAP** — reference mentions multi-clip context | Evaluate: assignment scope is single-property daily patrol; multi-clip is beyond assignment. Document as not in scope. | Document honestly; no implementation |
| **System page** | ✅ Yes — SystemPage with health, provider, database info | Not verified | None | Verify existing SystemPage | Current Vitest suite (28 passed); no SystemPage browser check in the latest demo journey |
| **Dashboard / Analytics** | ✅ Yes — AnalyticsPage with dashboard summary | Not verified | None | Test existing dashboard | Current API smoke: 49 passed, 0 failed (isolated run) |
| **Responsive UI** | ✅ Yes — latest authenticated Playwright audit checked five routes at 375/768/1024/1440 px | Not verified | None | Playwright responsive flow | Current audit: 20 combinations passed with no document/body horizontal overflow; generic browser E2E: 55 passed, 0 failed |

## Gaps Implemented

### Gap 1: Alert recommended actions

**Rationale:** The reference app has recommended actions for each alert. This is
relevant to the assignment's "raises security and safety alerts based on rules you
define" — providing an actionable recommendation makes alerts more useful.

**Implemented:** Every `ALERT_RULES` entry now carries a recommended action. The
engine stores it in alert evidence, and AlertsPage renders it on both alert cards
and the detail modal. The UI uses a wrench icon and preserves the existing card layout.

**Verification:** Backend tests assert every rule has a non-empty action and
scenario-generated alerts include it. The current recorder reviewed the recommended action and acknowledged a card, then verified the saved status; selected route stills are included under `evidence/walkthrough/` in the submission archive.

### Gap 2: Alert cooldown suppression

**Rationale:** The reference app has alert cooldowns (30 min per rule+object/zone)
so one loitering episode raises one alert, not one per frame. AeroSentinel currently
creates one alert per event, but repeated events at the same location within a short
window could spam alerts.

**Implemented:** `create_alert_for_event` uses a 30-minute cooldown for the same
rule, alert category, location, and monitoring session. It ignores acknowledged
alerts and refreshes the existing alert evidence/message instead of creating a
duplicate. Matching the underlying event rule keeps the two `drone_safety` rules
independent even though they share a display category.

**Verification:** Backend tests create two same-rule/location events and assert one
refreshed alert, then check that low-battery and high-altitude rules remain separate.

### Gap 3: Text frame injection

**Rationale:** The reference app allows typing frame descriptions for testing
emergencies ("Inject text frame"). This is relevant to the assignment's "Use AI to
generate at least one component, such as detection logic or alert rules" and allows
testing emergency scenarios without a drone.

**Implemented:** Authenticated `POST /api/videos/inject-frame` accepts a typed
description, session, optional location, timestamp, and same-session video link.
It creates a clearly labelled placeholder frame (`vision_provider: text_injection`,
`simulated: true`), keyword-matches basic object classes, and passes the frame through
event correlation, alert creation, and FTS indexing. It does not claim to be vision
model output. Emergency events are rule-dependent; for example, a person injected
into a configured restricted zone triggers a restricted-zone event and alert.

**Verification:** The backend acceptance test checks frame metadata, timestamp, linked
event and recommended-action alert, then finds the injected phrase through FTS search.
The final sequential reruns passed: 94 backend tests, 49 API smoke checks, 28 frontend tests, 55 generic browser E2E checks, 20 responsive checks, and the production build. The ten-scene recorder and final walkthrough media validation also completed.

## Capabilities Documented as Not In Scope

- **Cross-session object identity:** AeroSentinel explicitly does not claim
  same-object identity across days/cameras (would require re-identification).
  Per-session tracks are sufficient for the assignment.
- **Multi-clip context:** Beyond the assignment's single-property daily patrol scope.
- **Real-time drone feed:** The assignment says "Process simulated drone telemetry
  and video frames." AeroSentinel's simulated patrol is correctly labelled.
