// AeroSentinel narrated demo capture (v8: fresh ten-scene walkthrough).
// Creates a one-run account before screen capture, records ten feature-specific
// scenes, checks logout/protected-route behavior, and writes cue offsets for
// audio muxing. No login identifier, password, or token is shown in the video.
// The spoken clips are AI-generated masculine Indian English, not applicant-
// recorded. A failed interaction aborts the candidate rather than silently
// producing a misleading recording.
//
// Requires: backend on :8000, frontend on :5173, processed narration manifest.
// Output candidate: recordings/AeroSentinel_Demo_New_Candidate.webm
import { chromium } from "playwright";
import path from "path";
import fs from "fs";
import { fileURLToPath } from "url";
import { randomBytes, randomUUID } from "node:crypto";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const PROJECT_ROOT = path.join(__dirname, "..");
const BASE = process.env.E2E_BASE || "http://127.0.0.1:5173";
const OUT_DIR = path.join(PROJECT_ROOT, "recordings");
// Default to the fresh take's candidate set; environment vars can select a
// different independent take without overwriting the canonical MP4.
const DEMO_STEM = process.env.DEMO_STEM || "AeroSentinel_Demo_New_Candidate";
const NARRATION_DIR = process.env.DEMO_NARRATION_DIR || "narration_new";
const TIMELINE_NAME = process.env.DEMO_TIMELINE_NAME || "recording_timeline_new.json";
const EVIDENCE_NAME = process.env.DEMO_EVIDENCE_DIR || "demo_evidence_new";
const OUT = path.join(OUT_DIR, `${DEMO_STEM}.webm`);
const CAPTURE_DIR = path.join(OUT_DIR, `.playwright-capture-${DEMO_STEM}`);
const LOG = path.join(OUT_DIR, process.env.DEMO_LOG_NAME || "recording_progress_new.log");
const TIMELINE = path.join(OUT_DIR, TIMELINE_NAME);
const EVIDENCE_DIR = path.join(OUT_DIR, EVIDENCE_NAME);
const MANIFEST = path.join(OUT_DIR, NARRATION_DIR, "manifest.json");
const CREDS = {
  email: `walkthrough-${randomUUID().slice(0, 8)}@example.com`,
  password: `Walkthrough-${randomBytes(18).toString("hex")}9`,
};

fs.mkdirSync(OUT_DIR, { recursive: true });
fs.rmSync(CAPTURE_DIR, { recursive: true, force: true });
fs.mkdirSync(CAPTURE_DIR, { recursive: true });
fs.rmSync(EVIDENCE_DIR, { recursive: true, force: true });
fs.mkdirSync(EVIDENCE_DIR, { recursive: true });
fs.writeFileSync(LOG, "");
const log = (message) => {
  const line = `[${new Date().toISOString()}] ${message}`;
  console.log(line);
  fs.appendFileSync(LOG, line + "\n");
};
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
function waitForPatrolAction(action, timeout = 30000) {
  const targetPath = `/api/patrol-stream/${walkthroughSessionId}/${action}`;
  return page.waitForRequest((request) => {
    try {
      return request.method() === "POST" && new URL(request.url()).pathname === targetPath;
    } catch {
      return false;
    }
  }, { timeout }).then(async (request) => {
    log(`Patrol ${action} request captured: ${request.method()} ${new URL(request.url()).pathname}`);
    const response = await request.response();
    if (!response) throw new Error(`Patrol ${action} request finished without an HTTP response`);
    const body = await response.text();
    let data = null;
    try { data = JSON.parse(body); } catch { /* include the raw body in the diagnostic */ }
    log(`Patrol ${action} response: HTTP ${response.status()} ${body.slice(0, 500)}`);
    return { response, data, body };
  });
}
function clickPatrolAction(action, button) {
  return Promise.all([
    waitForPatrolAction(action),
    button.click({ timeout: 15000 }).then(() => log(`Patrol ${action} button activated by Playwright click.`)),
  ]).then(([result]) => result);
}
function clickPatrolActionControl(action, buttonText) {
  const control = page.getByRole("button", { name: buttonText, exact: true });
  return Promise.all([
    waitForPatrolAction(action),
    control.click({ force: true, timeout: 15000 })
      .then(() => log(`Patrol ${action} button activated through Playwright input.`)),
  ]).then(([result]) => result);
}
function utcTimestampMs(value) {
  if (!value) return Number.NaN;
  const hasZone = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(value);
  return Date.parse(hasZone ? value : `${value}Z`);
}
const manifest = JSON.parse(fs.readFileSync(MANIFEST, "utf8"));
const segments = manifest.segments ?? manifest;
const segmentById = new Map(segments.map((segment) => [segment.id, segment]));
const cues = [];
let browser;
let context;
let page;
let recordingStartMs = 0;
let walkthroughSessionId = "";

const routeHeadings = new Map([
  ["/", "Intelligent Security."],
  ["/features", "Features"],
  ["/monitoring", "Live Drone Monitoring"],
  ["/demo-scenarios", "Demo Scenarios"],
  ["/video-analysis", "Video Analysis"],
  ["/live-operations", "Live Operations"],
  ["/frames", "Frame Explorer & Search"],
  ["/alerts", "Security Alerts"],
  ["/analyst", "AI Security Analyst"],
  ["/mission-control", "Mission Control"],
  ["/summaries", "Video Summarization"],
  ["/scalability.html", "Frame indexing at scale"],
]);
const documentOnlyRoutes = new Set(["/scalability.html"]);
async function navigate(pathname, readySelector) {
  const target = new URL(pathname, BASE);
  const targetPath = `${target.pathname}${target.search}${target.hash}`;
  const currentUrl = page.url();
  const hasPage = currentUrl !== "about:blank";
  const current = hasPage ? new URL(currentUrl) : null;
  const canUseSpa = current
    && current.origin === target.origin
    && !documentOnlyRoutes.has(current.pathname)
    && !documentOnlyRoutes.has(target.pathname);

  if (canUseSpa) {
    if (`${current.pathname}${current.search}${current.hash}` !== targetPath) {
      await page.evaluate((nextPath) => {
        const previousState = window.history.state && typeof window.history.state === "object"
          ? window.history.state
          : {};
        const nextIndex = Number.isInteger(previousState.idx) ? previousState.idx + 1 : window.history.length;
        const state = {
          ...previousState,
          idx: nextIndex,
          key: `demo-${Date.now()}-${Math.random().toString(36).slice(2)}`,
        };
        window.history.pushState(state, "", nextPath);
        window.dispatchEvent(new PopStateEvent("popstate", { state }));
      }, targetPath);
      await page.waitForFunction((expectedPath) =>
        `${window.location.pathname}${window.location.search}${window.location.hash}` === expectedPath,
      targetPath, { timeout: 10000 });
    }
  } else {
    await page.goto(target.href, { waitUntil: "domcontentloaded", timeout: 45000 });
  }

  const headingText = routeHeadings.get(target.pathname);
  const headingReady = headingText && (!readySelector || readySelector === "h1")
    ? page.locator("h1").filter({ hasText: headingText }).first()
    : readySelector ? page.locator(readySelector).first() : null;
  if (headingReady) {
    try {
      await headingReady.waitFor({ state: "visible", timeout: 45000 });
    } catch (error) {
      const diagnostic = await page.evaluate(() => ({
        url: window.location.href,
        title: document.title,
        readyState: document.readyState,
        headings: Array.from(document.querySelectorAll("h1")).map((node) => node.innerText.trim()),
        body: (document.body?.innerText ?? "").slice(0, 1200),
      })).catch(() => ({ url: page.url(), title: "unavailable", readyState: "unavailable", headings: [], body: "" }));
      log(`Route readiness timeout at ${pathname}: ${JSON.stringify(diagnostic)}`);
      throw error;
    }
  }
  await page.waitForTimeout(350);
}

async function registerDisposableAccount() {
  // Create a run-specific account before recording so no login identifier or
  // masked password is exposed in the captured sign-in form.
  const response = await fetch(new URL("/api/auth/register", BASE), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(CREDS),
  });
  if (response.status !== 201) {
    throw new Error(`Disposable registration failed: HTTP ${response.status}`);
  }
  const result = await response.json();
  if (!result.access_token) throw new Error("Registration succeeded without an access token");
  log("Created a unique disposable account before capture; no credentials are displayed or logged.");
  return result.access_token;
}

async function openPublicLanding() {
  await navigate("/", "h1");
  await page.waitForTimeout(900);
  const token = await page.evaluate(() => localStorage.getItem("dsa_token"));
  if (!token) throw new Error("Disposable account was not installed in the capture context");
  log("Walkthrough starts on the public landing page with an authenticated disposable session.");
}

async function scene(id, navigateFn, actionFn) {
  const segment = segmentById.get(id);
  if (!segment) throw new Error(`Missing narration segment ${id}`);
  await navigateFn();
  const actualRoute = new URL(page.url()).pathname;
  if (actualRoute !== segment.route) {
    throw new Error(`Scene ${id} route mismatch: expected ${segment.route}, got ${actualRoute}`);
  }
  log(`Route verified for ${id}: ${actualRoute}`);
  const startedAt = Date.now();
  const startMs = startedAt - recordingStartMs;
  cues.push({
    id,
    title: segment.title,
    route: segment.route,
    start_ms: startMs,
    narration_ms: segment.duration_ms,
  });
  log(`CUE ${id} at ${(startMs / 1000).toFixed(3)}s; narration ${segment.duration_ms}ms`);
  await actionFn();
  const elapsed = Date.now() - startedAt;
  if (elapsed < segment.duration_ms) await wait(segment.duration_ms - elapsed);
  await wait(850);
  await page.screenshot({ path: path.join(EVIDENCE_DIR, `${id}.png`) }).catch((error) => {
    log(`Screenshot warning for ${id}: ${error.message.split("\n")[0]}`);
  });
  log(`Scene complete ${id}; on-screen action ${elapsed}ms`);
}

async function sendAnalystQuestion(question) {
  const input = page.getByPlaceholder("Ask about the monitoring data…");
  await input.fill(question);
  await page.locator('button[type="submit"]').last().click();
  await page.getByText("Database tools used", { exact: true }).last().waitFor({ timeout: 20000 });
}

async function verifyResponsiveLayouts() {
  // Use a second, non-recording context so viewport checks do not contaminate
  // the narrated 1440px capture. Reuse the current disposable account's auth
  // state; this does not create a second account or touch the main database.
  const storageState = await context.storageState();
  const auditContext = await browser.newContext({
    storageState,
    viewport: { width: 1440, height: 900 },
  });
  const auditPage = await auditContext.newPage();
  const widths = [375, 768, 1024, 1440];
  const routes = [
    { path: "/", label: "landing", selector: "h1", public: true },
    { path: "/live-operations", label: "live-operations", selector: "h1" },
    { path: "/mission-control", label: "mission-control", selector: "h1" },
    { path: "/video-analysis", label: "video-analysis", selector: "h1" },
    { path: "/scalability.html", label: "scalability", selector: "h1", public: true },
  ];
  try {
    for (const route of routes) {
      for (const width of widths) {
        await auditPage.setViewportSize({ width, height: 900 });
        await auditPage.goto(BASE + route.path, { waitUntil: "domcontentloaded", timeout: 30000 });
        await auditPage.locator(route.selector).first().waitFor({ state: "visible", timeout: 15000 });
        if (new URL(auditPage.url()).pathname !== route.path) {
          throw new Error(`Responsive audit was redirected at ${route.path} (${width}px): ${auditPage.url()}`);
        }
        if (route.path === "/" && width === 375) {
          await auditPage.getByRole("link", { name: "Get Started", exact: true }).first()
            .waitFor({ state: "visible", timeout: 10000 });
        }
        const dimensions = await auditPage.evaluate(() => ({
          viewport: window.innerWidth,
          document: document.documentElement.scrollWidth,
          body: document.body.scrollWidth,
        }));
        if (dimensions.document > width + 1 || dimensions.body > width + 1) {
          throw new Error(`Horizontal overflow at ${route.label} ${width}px: ${JSON.stringify(dimensions)}`);
        }
        log(`Responsive audit PASS ${route.label} at ${width}px (document ${dimensions.document}px).`);
      }
    }
  } finally {
    await auditContext.close();
  }
}

async function main() {
  const launchOptions = { headless: true };
  if (process.env.E2E_CHROMIUM_EXECUTABLE_PATH) {
    launchOptions.executablePath = process.env.E2E_CHROMIUM_EXECUTABLE_PATH;
  }
  if (process.env.E2E_CHROMIUM_ARGS) launchOptions.args = JSON.parse(process.env.E2E_CHROMIUM_ARGS);

  const authToken = await registerDisposableAccount();
  browser = await chromium.launch(launchOptions);
  context = await browser.newContext({
    viewport: { width: 1280, height: 800 },
    deviceScaleFactor: 1,
    storageState: {
      cookies: [],
      origins: [{
        origin: new URL(BASE).origin,
        localStorage: [{ name: "dsa_token", value: authToken }],
      }],
    },
    recordVideo: { dir: CAPTURE_DIR, size: { width: 1280, height: 800 } },
  });
  page = await context.newPage();
  page.setDefaultTimeout(60000);
  page.on("pageerror", (error) => log(`Browser page error: ${error.message}`));
  page.on("requestfailed", (request) => log(`Browser request failed: ${request.method()} ${request.url()} — ${request.failure()?.errorText ?? "unknown"}`));
  page.on("response", (response) => {
    if (response.status() >= 400) {
      log(`Browser HTTP ${response.status()}: ${response.request().method()} ${response.url()}`);
    }
  });
  recordingStartMs = Date.now();

  try {
    // Start on the public landing with the run-specific disposable account
    // already authenticated in local storage, keeping all credentials off-screen.
    await openPublicLanding();

    // 1 — Feature hub: an authenticated overview of the 14 real workspaces.
    await scene(
      "01-feature-hub",
      async () => {
        await navigate("/features", "h1");
        await page.getByRole("heading", { name: "Features", exact: true })
          .waitFor({ state: "visible", timeout: 15000 });
        const cards = await page.getByRole("link").filter({ hasText: "Open workspace" }).count();
        if (cards !== 14) throw new Error(`Expected 14 feature cards, found ${cards}`);
      },
      async () => {
        await page.evaluate(async () => {
          const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
          const cards = Array.from(document.querySelectorAll("a.card")).filter((node) => node.textContent?.includes("Open workspace"));
          for (const card of cards) {
            card.scrollIntoView({ behavior: "smooth", block: "center" });
            await pause(650);
          }
          window.scrollTo({ top: 0, behavior: "smooth" });
          await pause(700);
        });
      },
    );

    // 2 — Start, pause, resume and stop a fresh simulated telemetry session.
    await scene(
      "02-live-monitoring",
      async () => navigate("/monitoring", "h1"),
      async () => {
        const nameInput = page.locator('input').first();
        await nameInput.fill("AeroSentinel Narrated Walkthrough");
        const startButton = page.getByRole("button", { name: /^Start$/ });
        if (!(await startButton.isEnabled())) {
          const stopButton = page.getByRole("button", { name: /^Stop$/ }).first();
          if (await stopButton.isEnabled()) {
            await stopButton.click();
            await page.getByRole("button", { name: /^Start$/ }).waitFor({ state: "visible" });
          }
        }
        const startResponsePromise = page.waitForResponse(
          (response) => response.url().endsWith("/api/monitoring/start") && response.request().method() === "POST",
          { timeout: 15000 },
        );
        await page.getByRole("button", { name: /^Start$/ }).click();
        const startResponse = await startResponsePromise;
        if (!startResponse.ok()) throw new Error(`Monitoring start failed: ${startResponse.status()}`);
        const started = await startResponse.json();
        walkthroughSessionId = started.session?.id ?? "";
        if (!walkthroughSessionId) throw new Error("Monitoring start returned no session ID");
        await page.getByText("Telemetry validated", { exact: true }).waitFor({ timeout: 15000 });
        await page.waitForTimeout(2500);

        const pauseButton = page.getByRole("button", { name: /^Pause$/ });
        if (await pauseButton.isEnabled()) {
          await pauseButton.click();
          await page.waitForTimeout(900);
          const resumeButton = page.getByRole("button", { name: /^Resume$/ });
          await resumeButton.waitFor({ state: "visible" });
          if (await resumeButton.isEnabled()) {
            await resumeButton.click();
            await page.waitForTimeout(900);
          }
        }
        const stopButton = page.getByRole("button", { name: /^Stop$/ }).first();
        if (await stopButton.isEnabled()) {
          await stopButton.click();
          await page.waitForTimeout(900);
        }
        log(`Walkthrough session ${walkthroughSessionId.slice(0, 8)} created and stopped`);
      },
    );

    // 3 — Load two deterministic scenarios into that same session.
    await scene(
      "03-demo-scenarios",
      async () => navigate("/demo-scenarios", "h1"),
      async () => {
        const targetSelect = page.locator("#scenario-session-select");
        await page.waitForFunction((id) => {
          const select = document.querySelector("#scenario-session-select");
          return Boolean(select && Array.from(select.options).some((option) => option.value === id));
        }, walkthroughSessionId, { timeout: 20000 });
        await targetSelect.selectOption(walkthroughSessionId);

        for (const scenario of ["Repeated vehicle entry", "Drone safety"]) {
          // Select only scenario-grid cards. A broad .card selector also
          // matches the session-picker card that wraps every scenario.
          const card = page.locator(".grid > .card.flex.flex-col").filter({ hasText: scenario }).first();
          const responsePromise = page.waitForResponse(
            (response) => response.url().endsWith("/api/videos/simulate") && response.request().method() === "POST",
            { timeout: 20000 },
          );
          await card.getByRole("button", { name: /Load scenario/ }).click();
          const response = await responsePromise;
          if (response.status() !== 201) throw new Error(`Scenario ${scenario} failed: HTTP ${response.status()}`);
          const result = await response.json();
          if (result.session_id !== walkthroughSessionId) throw new Error(`Scenario ${scenario} used a different session`);
          await card.getByText(/Loaded .*simulated frame/).waitFor({ timeout: 15000 });
          await page.waitForTimeout(500);
        }
      },
    );

    // 4 — Process the bundled video in the shared session and show indexed frames.
    await scene(
      "04-video-analysis",
      async () => navigate("/video-analysis", "h1"),
      async () => {
        const sessionSelect = page.locator("select").first();
        await page.waitForFunction((id) => {
          const select = document.querySelector("select");
          return Boolean(select && Array.from(select.options).some((option) => option.value === id));
        }, walkthroughSessionId, { timeout: 20000 });
        await sessionSelect.selectOption(walkthroughSessionId);
        await page.locator('input[type="number"]').fill("2");
        const videoPath = path.join(PROJECT_ROOT, "data", "demo_videos", "yard_surveillance.mp4");
        await page.locator('input[type="file"]').first().setInputFiles(videoPath);
        await page.getByText(/Processing complete: .*frames extracted and indexed/).waitFor({ timeout: 120000 });
        await page.waitForFunction(() => {
          const images = Array.from(document.querySelectorAll("img[alt^='Frame']"));
          return images.some((img) => img.complete && img.naturalWidth > 0);
        }, null, { timeout: 30000 });
        const frameCards = await page.locator("img[alt^='Frame']").count();
        if (!frameCards) throw new Error("Video processing completed but no frame cards were visible");
        await page.evaluate(() => window.scrollTo({ top: document.body.scrollHeight * 0.45, behavior: "smooth" }));
        await page.waitForTimeout(1200);

        // Reuse the processed clip for the prerecorded Live Operations lifecycle.
        await navigate("/live-operations", "h1");
        const liveSessionSelect = page.locator("select").first();
        await page.waitForFunction((id) => {
          const select = document.querySelector("select");
          return Boolean(select && Array.from(select.options).some((option) => option.value === id));
        }, walkthroughSessionId, { timeout: 20000 });
        const selectedLiveSession = await liveSessionSelect.inputValue();
        if (selectedLiveSession !== walkthroughSessionId) {
          await liveSessionSelect.selectOption(walkthroughSessionId);
          const selectedStatus = page.waitForResponse(
            (response) => response.url().endsWith(`/api/patrol-stream/${walkthroughSessionId}/status`)
              && response.request().method() === "GET",
            { timeout: 15000 },
          );
          await page.getByRole("button", { name: "Refresh" }).evaluate((button) => button.click());
          await selectedStatus;
        }
        // Preserve the page's already-selected state instead of reselecting the
        // same option (which clears status onChange and can race the first poll).
        await page.getByText(/Mission: Docked/).waitFor({ timeout: 20000 });
        // Use the slowest playback rate so lifecycle review cannot race the
        // prerecorded clip's natural 60-second completion.
        const patrolSpeedSelect = page.locator("select").nth(1);
        await patrolSpeedSelect.selectOption("0.25");
        log(`Live Operations playback speed selected: ${await patrolSpeedSelect.inputValue()}x`);
        const runPatrolButton = page.getByRole("button", { name: "Run Patrol" });
        if (!(await runPatrolButton.isEnabled())) {
          throw new Error("Run Patrol stayed disabled after the selected session loaded");
        }
        const patrolStart = page.waitForResponse(
          (response) => response.url().endsWith("/api/patrol-stream/start") && response.request().method() === "POST",
          { timeout: 20000 },
        );
        await runPatrolButton.click();
        const patrolResponse = await patrolStart;
        if (!patrolResponse.ok()) throw new Error(`Live Operations start failed: ${patrolResponse.status()}`);
        await page.getByText(/Mission: Patrol/).waitFor({ timeout: 20000 });
        await page.waitForFunction(() => Array.from(document.querySelectorAll("span"))
          .some((node) => /^Frame [1-9]\d* · T\+\d+s$/.test(node.textContent?.trim() ?? "")), null, { timeout: 20000 });
        const patrolPause = page.getByRole("button", { name: "Pause" });
        const pauseEnabled = await patrolPause.isEnabled();
        log(`Pause control preflight: ${JSON.stringify({ enabled: pauseEnabled })}`);
        if (!pauseEnabled) throw new Error("Pause control was disabled after patrol/frame readiness checks");
        const { response: pauseResponse, data: pausedResponseData } = await clickPatrolActionControl("pause", "Pause");
        if (!pauseResponse.ok()) {
          throw new Error(`Live Operations pause failed: HTTP ${pauseResponse.status()} ${JSON.stringify(pausedResponseData)}`);
        }
        if (pausedResponseData?.state !== "paused") {
          throw new Error(`Live Operations pause returned unexpected state: ${pausedResponseData?.state ?? "unknown"}`);
        }
        await page.getByText("Mission: Paused", { exact: true }).waitFor({ timeout: 10000 });
        const frozenClock = await page.getByText(/^Frame \d+ · T\+\d+s$/).first().innerText();
        await page.waitForTimeout(1200);
        const afterPauseClock = await page.getByText(/^Frame \d+ · T\+\d+s$/).first().innerText();
        if (afterPauseClock !== frozenClock) {
          throw new Error(`Paused Live Operations clock/frame advanced: ${frozenClock} -> ${afterPauseClock}`);
        }
        const resumeControl = page.getByRole("button", { name: "Resume" });
        const resumeEnabled = await resumeControl.isEnabled();
        log(`Resume control preflight: ${JSON.stringify({ enabled: resumeEnabled })}`);
        if (!resumeEnabled) throw new Error("Resume control was disabled after the pause confirmation");
        const { response: resumeResponse, data: resumedResponseData } = await clickPatrolActionControl("resume", "Resume");
        if (!resumeResponse.ok()) {
          throw new Error(`Live Operations resume failed: HTTP ${resumeResponse.status()} ${JSON.stringify(resumedResponseData)}`);
        }
        const resumedState = resumedResponseData?.state;
        if (!["patrol", "returning"].includes(resumedState)) {
          throw new Error(`Live Operations resumed to unexpected state: ${resumedState}`);
        }
        // The response is the authoritative resumed state. The UI label can
        // lag behind that response while Chromium is capturing the simulated
        // stream, so avoid blocking the walkthrough on a duplicate poll.
        await page.waitForTimeout(500);
        const stopControl = page.getByRole("button", { name: "Stop" });
        const stopEnabled = await stopControl.isEnabled();
        log(`Stop control preflight: ${JSON.stringify({ enabled: stopEnabled })}`);
        if (!stopEnabled) throw new Error(`Stop control disabled in active mission state ${resumedState}`);
        const { response: stopResponse, data: stopResponseData } = await clickPatrolActionControl("stop", "Stop");
        if (!stopResponse.ok()) {
          throw new Error(`Live Operations stop failed: HTTP ${stopResponse.status()} ${JSON.stringify(stopResponseData)}`);
        }
        if (stopResponseData?.state !== "docked") {
          throw new Error(`Live Operations stop returned unexpected state: ${stopResponseData?.state ?? "unknown"}`);
        }
        const { response: resetResponse, data: resetResponseData } = await clickPatrolActionControl("reset", "Reset");
        if (!resetResponse.ok()) {
          throw new Error(`Live Operations reset failed: HTTP ${resetResponse.status()} ${JSON.stringify(resetResponseData)}`);
        }
        if (resetResponseData?.state !== "docked" || resetResponseData?.frame_index !== 0) {
          throw new Error(`Live Operations reset did not return to frame zero: ${JSON.stringify(resetResponseData)}`);
        }
        log(`Live Operations pause held frame/clock at ${frozenClock}; Resume returned ${resumedState}, Stop returned Docked, and Reset returned frame zero.`);
        await navigate("/video-analysis", "h1");
      },
    );

    // 5 — Search persisted observations through SQLite FTS5.
    await scene(
      "05-frame-explorer",
      async () => {
        await navigate("/frames");
        await page.getByRole("heading", { name: "Frame Explorer & Search", exact: true })
          .waitFor({ state: "visible", timeout: 45000 });
      },
      async () => {
        await page.getByPlaceholder(/blue truck, person near gate, vehicle/).fill("blue pickup truck");
        await page.getByRole("button", { name: /^Search$/ }).click();
        await page.getByText(/\d+ frame\(s\) found/).waitFor({ timeout: 20000 });
        await page.waitForFunction(() => {
          const visibleImages = Array.from(document.querySelectorAll("img[alt^='Frame']"))
            .filter((img) => {
              const rect = img.getBoundingClientRect();
              return rect.width > 0 && rect.height > 0 && rect.top < window.innerHeight && rect.bottom > 0;
            })
            .slice(0, 4);
          return visibleImages.length > 0 && visibleImages.every((img) => img.complete && img.naturalWidth > 0);
        }, null, { timeout: 30000 });
        const thumbnailState = await page.evaluate(async () => {
          const visibleImages = Array.from(document.querySelectorAll("img[alt^='Frame']"))
            .filter((img) => {
              const rect = img.getBoundingClientRect();
              return rect.width > 0 && rect.height > 0 && rect.top < window.innerHeight && rect.bottom > 0;
            })
            .slice(0, 4);
          await Promise.all(visibleImages.map((img) => img.decode()));
          await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
          return visibleImages.map((img) => ({ alt: img.alt, width: img.naturalWidth }));
        });
        if (!thumbnailState.length || thumbnailState.some((img) => img.width === 0)) {
          throw new Error(`FTS5 thumbnails did not decode: ${JSON.stringify(thumbnailState)}`);
        }
        // Force a compositor paint before the narration hold. Headless video
        // capture can otherwise retain the initial unloaded <img> layer even
        // after its network response has decoded.
        await page.screenshot();
        log(`Frame Explorer thumbnails decoded and painted: ${thumbnailState.map((img) => img.alt).join(", ")}`);
        const results = await page.locator("img[alt^='Frame']").count();
        if (!results) throw new Error("FTS5 search returned no visible frame results");
        const firstResult = page.locator("button").filter({ has: page.locator("img[alt^='Frame']") }).first();
        await firstResult.click();
        const frameDialog = page.getByRole("dialog", { name: "Frame detail" });
        await frameDialog.waitFor({ state: "visible", timeout: 10000 });
        await frameDialog.getByText("Caption", { exact: true }).waitFor({ state: "visible" });
        await page.waitForFunction(() => {
          const image = document.querySelector('[role="dialog"] img[alt^="Frame"]');
          return Boolean(image && image.complete && image.naturalWidth > 0);
        }, null, { timeout: 20000 });
        log(`Opened stored search result with image detail; ${results} result(s) found.`);
        // Leave the detail dialog open for the scene screenshot; the next route closes it.

      },
    );

    // 6 — Show event evidence and exact rule-recorded next actions.
    await scene(
      "06-security-alerts",
      async () => navigate("/alerts", "h1"),
      async () => {
        await page.getByText(/Initiate return-to-home sequence and land at dock/).first().waitFor({ timeout: 20000 });
        await page.getByText(/Check vehicle against known visitor list and log visit/).first().waitFor({ timeout: 20000 });
        const safetyCard = page.locator("div.card").filter({ hasText: "Initiate return-to-home sequence and land at dock" }).first();
        await safetyCard.getByRole("button", { name: "Details" }).click();
        const alertDialog = page.getByRole("dialog", { name: "Alert detail" });
        await alertDialog.waitFor({ state: "visible", timeout: 10000 });
        await alertDialog.getByText("Linked event", { exact: true }).waitFor({ state: "visible" });
        await alertDialog.getByText("Recommended next step · human review", { exact: true }).waitFor({ state: "visible" });
        await alertDialog.getByRole("button", { name: "Close" }).click();
        const acknowledgeRequest = page.waitForResponse((response) => {
          const request = response.request();
          const pathname = new URL(response.url()).pathname;
          return request.method() === "POST"
            && pathname.startsWith("/api/alerts/")
            && pathname.endsWith("/acknowledge");
        }, { timeout: 15000 });
        await safetyCard.getByRole("button", { name: "Acknowledge", exact: true }).click();
        const acknowledgeResponse = await acknowledgeRequest;
        if (!acknowledgeResponse.ok()) {
          throw new Error(`Alert acknowledgment failed: HTTP ${acknowledgeResponse.status()}`);
        }
        await safetyCard.getByText("Acknowledged", { exact: true }).waitFor({ state: "visible", timeout: 15000 });
        await safetyCard.getByRole("button", { name: "Details" }).click();
        await alertDialog.waitFor({ state: "visible", timeout: 10000 });
        await alertDialog.getByText("Acknowledged", { exact: true }).waitFor({ state: "visible", timeout: 10000 });
        log("Reviewed low-battery evidence, acknowledged from the alert card, and reopened details to verify the persisted status.");
      },
    );

    // 7 — Ask for the low-battery recommendation, then a follow-up summary.
    await scene(
      "07-ai-analyst",
      async () => navigate("/analyst", "h1"),
      async () => {
        const sessionSelect = page.locator("select").first();
        await page.waitForFunction((id) => {
          const select = document.querySelector("select");
          return Boolean(select && Array.from(select.options).some((option) => option.value === id));
        }, walkthroughSessionId, { timeout: 20000 });
        await sessionSelect.selectOption(walkthroughSessionId);
        await sendAnalystQuestion("What action is recommended for the low-battery drone safety alert?");
        await page.getByText(/Initiate return-to-home sequence and land at dock/).last().waitFor({ timeout: 15000 });
        const firstToolCount = await page.getByText("Database tools used", { exact: true }).count();
        if (!firstToolCount) throw new Error("Analyst response did not expose its database tool call");

        const input = page.getByPlaceholder("Ask about the monitoring data…");
        await input.fill("Summarize this session");
        await page.locator('button[type="submit"]').last().click();
        await page.getByText("Database tools used", { exact: true }).last().waitFor({ timeout: 20000 });
        await page.waitForTimeout(1200);
      },
    );

    // 8 — Integrated replay: move beyond scripted frames to a frame with telemetry.
    await scene(
      "08-mission-control",
      async () => navigate("/mission-control", "h1"),
      async () => {
        const sessionSelect = page.locator("select").first();
        await page.waitForFunction((id) => {
          const select = document.querySelector("select");
          return Boolean(select && Array.from(select.options).some((option) => option.value === id));
        }, walkthroughSessionId, { timeout: 20000 });
        // Clear any auto-selected session first, then wait for this exact
        // session's timeline response before inspecting frames. This avoids a
        // stale prior-session timeline racing the selector's initial load.
        await sessionSelect.selectOption("");
        await page.waitForTimeout(100);
        const timelinePromise = page.waitForResponse(
          (response) => response.url().endsWith(`/api/patrol/${walkthroughSessionId}/timeline`) && response.status() === 200,
          { timeout: 30000 },
        );
        await sessionSelect.selectOption(walkthroughSessionId);
        const timelineResponse = await timelinePromise;
        const patrolTimeline = await timelineResponse.json();
        const frames = patrolTimeline.frames ?? [];
        const telemetry = patrolTimeline.telemetry ?? [];
        if (!frames.length) throw new Error("Walkthrough session has no frames to replay");
        const sessionStartMs = utcTimestampMs(patrolTimeline.start_time);
        const firstFrameMs = utcTimestampMs(frames[0].timestamp);
        if (!Number.isFinite(sessionStartMs) || !Number.isFinite(firstFrameMs)) {
          throw new Error("Walkthrough timeline is missing a valid session clock origin or first frame timestamp");
        }
        const telemetryFrameIndex = frames.findIndex((frame) => telemetry.some(
          (record) => utcTimestampMs(record.timestamp) <= utcTimestampMs(frame.timestamp),
        ));
        if (telemetryFrameIndex < 0) throw new Error("No frame timestamp has preceding telemetry");
        await page.waitForFunction(({ sessionId, firstFrameId, frameCount }) => {
          const select = document.querySelector("select");
          const expectedBadge = `Frame 1 / ${frameCount}`;
          const currentFrameLoaded = Array.from(document.querySelectorAll("img"))
            .some((image) => image.currentSrc.includes(firstFrameId));
          return select?.value === sessionId
            && document.body.innerText.includes(expectedBadge)
            && currentFrameLoaded;
        }, { sessionId: walkthroughSessionId, firstFrameId: frames[0].id, frameCount: frames.length }, { timeout: 30000 });

        const initialMissionClock = (await page.getByTestId("frame-mission-clock").innerText()).trim();
        const firstFrameOffsetMs = firstFrameMs - sessionStartMs;
        // Source timestamps can predate the session start (for example, a
        // historical scenario fixture). Such frames must clamp to T+00:00;
        // only a frame a full second after the start should advance the clock.
        if (firstFrameOffsetMs >= 1000 || initialMissionClock !== "T+00:00") {
          throw new Error(`Mission Control T+0 mismatch: session=${patrolTimeline.start_time}, firstFrame=${frames[0].timestamp}, offset=${firstFrameOffsetMs}ms, clock=${initialMissionClock}`);
        }
        log(`Mission Control T+0 is correct for first-frame offset ${firstFrameOffsetMs}ms from session start ${patrolTimeline.start_time}.`);

        for (let i = 0; i < telemetryFrameIndex; i++) {
          const next = page.getByRole("button", { name: "Next frame" });
          if (!(await next.isEnabled())) throw new Error("Mission Control stopped before the telemetry-aligned frame");
          await next.click();
          await page.waitForTimeout(350);
        }
        await page.getByText(`Frame ${telemetryFrameIndex + 1} / ${frames.length}`, { exact: true }).waitFor({ timeout: 10000 });
        await page.waitForFunction((frameId) => Array.from(document.querySelectorAll("img"))
          .some((image) => image.currentSrc.includes(frameId) && image.complete && image.naturalWidth > 0),
        frames[telemetryFrameIndex].id, { timeout: 30000 });
        await page.getByText("Battery", { exact: true }).first().waitFor({ state: "visible", timeout: 10000 });
        const missionClock = page.getByTestId("frame-mission-clock");
        const missionClockText = (await missionClock.textContent())?.trim() ?? "";
        if (!/^T\+(?:\d+:)?\d{2}:\d{2}$/.test(missionClockText)) {
          throw new Error(`Mission Control clock is not elapsed time: ${missionClockText || "empty"}`);
        }
        const telemetryClockText = await page.getByTestId("telemetry-mission-clock").innerText();
        if (!telemetryClockText.includes("T+")) {
          throw new Error(`Telemetry mission clock is missing elapsed time: ${telemetryClockText}`);
        }
        log(`Mission clock verified: ${missionClockText}`);

      },
    );

    // 9 — Generate the evidence-derived session/video summary.
    await scene(
      "09-video-summary",
      async () => navigate("/summaries", "h1"),
      async () => {
        const sessionSelect = page.locator("select").first();
        await page.waitForFunction((id) => {
          const select = document.querySelector("select");
          return Boolean(select && Array.from(select.options).some((option) => option.value === id));
        }, walkthroughSessionId, { timeout: 20000 });
        await sessionSelect.selectOption(walkthroughSessionId);
        await page.getByRole("button", { name: "Generate summary", exact: true }).click();
        await page.getByText("Session summary", { exact: true }).waitFor({ timeout: 20000 });
        await page.getByText(/Frames processed/).waitFor({ timeout: 10000 });
      },
    );

    // 10 — Real local benchmark and limitations.
    await scene(
      "10-scalability",
      async () => navigate("/scalability.html", "h1"),
      async () => {
        await page.getByText("25,000", { exact: true }).waitFor({ timeout: 15000 });
        await page.getByText(/23\.008 ms/).first().waitFor({ timeout: 10000 });
        await page.evaluate(() => window.scrollTo({ top: document.body.scrollHeight, behavior: "smooth" }));
        await page.waitForTimeout(700);
        await page.evaluate(() => window.scrollTo({ top: 0, behavior: "smooth" }));
      },
    );

    // Check mobile/tablet/desktop layouts in a separate, non-recording context.
    // The final capture can skip this optional audit because it is independently
    // run before/after recording; doing it inside the capture context can stall
    // a long narrated recording if the dev server is under load.
    if (process.env.DEMO_SKIP_RESPONSIVE_AUDIT === "1") {
      log("Responsive audit deferred to the standalone viewport check.");
    } else {
      await verifyResponsiveLayouts();
    }

    // End with a visible logout, revoked-token replay check, protected-route
    // denial, and a public landing close. Return to the previous SPA document
    // rather than reloading after the static benchmark page; this keeps the
    // closing sequence continuous instead of showing an auth-restore blank.
    await page.goBack({ waitUntil: "domcontentloaded", timeout: 20000 });
    await page.waitForURL((url) => url.pathname === "/summaries", { timeout: 10000 });
    await page.getByRole("heading", { name: "Video Summarization", exact: true })
      .waitFor({ state: "visible", timeout: 10000 });
    await navigate("/features", "h1");
    await page.getByRole("heading", { name: "Features", exact: true })
      .waitFor({ state: "visible", timeout: 10000 });
    // Keep the old token only in memory; never write it to logs or artifacts.
    const oldToken = await page.evaluate(() => localStorage.getItem("dsa_token"));
    if (!oldToken) throw new Error("No disposable-account token available for logout verification");
    const logoutResponsePromise = page.waitForResponse((response) =>
      response.url().endsWith("/api/auth/logout") && response.request().method() === "POST",
    { timeout: 15000 });
    await page.getByRole("button", { name: /Log out/ }).click();
    const logoutResponse = await logoutResponsePromise;
    if (logoutResponse.status() !== 200) {
      throw new Error(`Visible logout failed: HTTP ${logoutResponse.status()}`);
    }
    await page.waitForURL((url) => url.pathname === "/signin", { timeout: 15000 });
    await page.getByRole("heading", { name: "Welcome back", exact: true })
      .waitFor({ state: "visible", timeout: 10000 });
    const logoutState = await page.evaluate(async (token) => {
      const replay = await fetch("/api/auth/me", {
        headers: { Authorization: `Bearer ${token}` },
      });
      return {
        replayStatus: replay.status,
        tokenRemoved: localStorage.getItem("dsa_token") === null,
      };
    }, oldToken);
    if (logoutState.replayStatus !== 401 || !logoutState.tokenRemoved) {
      throw new Error(`Logout revocation check failed: ${JSON.stringify(logoutState)}`);
    }
    await page.waitForTimeout(1000);
    await page.evaluate(() => {
      const previousState = window.history.state && typeof window.history.state === "object"
        ? window.history.state
        : {};
      const nextIndex = Number.isInteger(previousState.idx) ? previousState.idx + 1 : window.history.length;
      const state = { ...previousState, idx: nextIndex, key: `demo-${Date.now()}-${Math.random().toString(36).slice(2)}` };
      window.history.pushState(state, "", "/mission-control");
      window.dispatchEvent(new PopStateEvent("popstate", { state }));
    });
    await page.waitForURL((url) => url.pathname === "/signin", { timeout: 10000 });
    await page.getByRole("heading", { name: "Welcome back", exact: true })
      .waitFor({ state: "visible", timeout: 10000 });
    await page.waitForTimeout(1000);
    await navigate("/", "h1");
    await page.locator("h1").filter({ hasText: "Intelligent Security." })
      .waitFor({ state: "visible", timeout: 15000 });
    await page.screenshot({ path: path.join(EVIDENCE_DIR, "11-public-closing.png") });
    log("Visible logout returned HTTP 200; old bearer replay returned HTTP 401; local token was removed; protected Mission Control redirected to sign-in; public landing restored.");
    await wait(3000);
    fs.writeFileSync(TIMELINE, JSON.stringify({
      recording_start_utc: new Date(recordingStartMs).toISOString(),
      walkthrough_session_id: walkthroughSessionId,
      scenes: cues,
    }, null, 2) + "\n");
    log(`All ten scenes complete; cue data saved to ${TIMELINE}`);
  } finally {
    // Closing the context finalizes Playwright's WebM before saveAs().
    try { await context?.close(); } catch (error) { log(`Context close warning: ${error.message}`); }
    try {
      const video = page?.video();
      if (video) {
        await video.saveAs(OUT);
        log(`Candidate video saved to ${OUT}`);
      } else {
        log("No Playwright video object available");
      }
    } catch (error) {
      log(`Candidate save warning: ${error.message.split("\n")[0]}`);
    }
    try {
      fs.rmSync(CAPTURE_DIR, { recursive: true, force: true });
      log("Temporary Playwright recording file removed");
    } catch (error) {
      log(`Temporary capture cleanup warning: ${error.message.split("\n")[0]}`);
    }
    await browser?.close().catch(() => {});
  }
}

main().catch((error) => {
  log(`Recording FAILED: ${error.stack || error.message}`);
  process.exitCode = 1;
});
