# AeroSentinel — Test Summary

## Test suites (all passing)

| Suite | Command | Result |
|-------|---------|--------|
| Backend smoke | `python3 scripts/smoke_test.py` | **48 passed, 0 failed** |
| Backend pytest | `python3 -m pytest tests/ -v` | **33 passed, 0 failed** |
| Frontend Vitest | `npx vitest run` (in frontend/) | **9 passed, 0 failed** |
| Playwright E2E | `node scripts/e2e_test.mjs` | **14 passed, 0 failed** |
| TypeScript | `npx tsc -b` (in frontend/) | clean |
| Production build | `npx vite build` (in frontend/) | succeeds |

All suites re-verified after the AeroSentinel / Jocata design overhaul (rename,
landing rebuild, new hero image, whole-site styling). The smoke suite runs 48
checks against a freshly initialized database (the video-upload section is the
largest block; a `yard_surveillance.mp4` demo video is required for the full
count, and it is present in `data/demo_videos/`).

## E2E journey covered (Playwright, real Chromium)
1. Landing page renders, headline + CTA
2. Sign-in with real credentials
3. Features hub shows all 12 feature cards
4. Live monitoring: start, live simulated telemetry, stop
5. Video analysis: real upload + OpenCV frame extraction, frames shown
6. Demo scenarios: midnight-loitering scenario loaded via API
7. Security alerts: alerts generated from scenario events, acknowledge
8. Frame explorer: FTS5 full-text search returns frames
9. AI analyst: evidence-backed answer with tool-call display
10. Navigation: back-to-features hub, analytics page
11. Logout: redirects to sign-in; protected route blocked after logout
12. Responsive: landing usable at 375px viewport

## Bugs found & fixed during E2E/testing
1. **Video upload `session_id` sent as query param, backend expected Form field**
   - Frontend `VideoAnalysisPage.tsx` sent `params: { session_id }`; backend `/api/videos/upload`
     and `/api/videos/upload-image` require `session_id: str = Form(...)`.
   - Fixed: frontend now builds `FormData` with `session_id` appended.
2. **Frame images returned 401 on `<img src>`** (browsers cannot attach auth headers to `<img>`)
   - Backend `GET /api/frames/{id}/image` now accepts an optional `?token=` query param
     (validated explicitly when no Authorization header is present).
   - Frontend `frameImageUrl()` helper appends the token; used in VideoAnalysisPage + FrameExplorerPage.
3. **FTS5 search silently fell back to LIKE** — `app/agent/tools.py` passed a plain string to
   `db.execute()`, which SQLAlchemy 2.0 rejects (requires `text()`); the exception was swallowed.
   - Fixed: wrapped FTS query in `sqlalchemy.text()`. Frame search now returns `match_type: "fts"`.
4. **Monitoring `active` was True while paused** — status used `simulator.is_running()` (thread alive).
   - Added `simulator.is_active()` (running AND not paused); status endpoint uses it.
