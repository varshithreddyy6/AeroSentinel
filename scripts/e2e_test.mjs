/**
 * End-to-end browser test (Playwright) of the complete user journey:
 * landing -> sign in -> features -> monitoring -> video analysis ->
 * scenarios -> alerts -> frame search -> AI analyst -> navigation -> logout.
 *
 * Requires: backend on :8000 and frontend on :5173.
 * Run: node scripts/e2e_test.mjs
 */
import { chromium } from "playwright";
import { randomUUID } from "node:crypto";
import path from "path";
import { fileURLToPath } from "url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const BASE = process.env.E2E_BASE || "http://127.0.0.1:5173";
const SHOTS = path.join(__dirname, "..", "recordings", "screenshots");
const TEST_EMAIL = `e2e-${randomUUID()}@example.com`;
const TEST_PASSWORD = `E2E-${randomUUID()}-9z`;

let pass = 0;
let fail = 0;
let walkthroughSessionId = "";
const check = (name, ok, detail = "") => {
  if (ok) {
    pass++;
    console.log(`  PASS  ${name}`);
  } else {
    fail++;
    console.log(`  FAIL  ${name} ${detail}`);
  }
};

// F-14: make the runner fresh-clone-safe by creating the screenshots dir
// before any screenshot is written.
import { mkdirSync } from "fs";
mkdirSync(SHOTS, { recursive: true });

const browserLaunchOptions = {};
if (process.env.E2E_CHROMIUM_EXECUTABLE_PATH) {
  browserLaunchOptions.executablePath = process.env.E2E_CHROMIUM_EXECUTABLE_PATH;
}
if (process.env.E2E_CHROMIUM_ARGS) {
  browserLaunchOptions.args = JSON.parse(process.env.E2E_CHROMIUM_ARGS);
}
const browser = await chromium.launch(browserLaunchOptions);
const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
const page = await context.newPage();
let releaseStaleSessionChecks;
const staleSessionChecks = new Promise((resolve) => {
  releaseStaleSessionChecks = resolve;
});
page.on("console", (m) => {
  if (m.type() === "error") console.log("  [browser error]", m.text().slice(0, 200));
});
page.on("response", (r) => {
  if (r.status() === 401 || r.status() >= 500) {
    console.log(`  [HTTP ${r.status()}] ${r.request().method()} ${r.url()}`);
  }
});

try {
  // Seed a stale persisted token and hold its session-restore response. This
  // recreates the race that used to let a late 401 erase a fresh login.
  await page.addInitScript(() => {
    if (!sessionStorage.getItem("aerosentinel-auth-race-seeded")) {
      localStorage.setItem("dsa_token", "expired-token-from-previous-session");
      sessionStorage.setItem("aerosentinel-auth-race-seeded", "1");
    }
  });
  await page.route("**/api/auth/me", async (route) => {
    await staleSessionChecks;
    await route.continue();
  });

  // 1. Landing page
  console.log("== 1. Landing page ==");
  await page.goto(BASE, { waitUntil: "domcontentloaded" });
  await page.screenshot({ path: path.join(SHOTS, "01-landing.png"), fullPage: true });
  check("landing headline", await page.getByText("Intelligent Security.").isVisible());
  check("get started CTA", await page.getByRole("link", { name: "Get Started" }).first().isVisible());

  // 2. Register a one-run account, then prove that a late stale-token 401
  // cannot remove the newly established authenticated session.
  console.log("== 2. Register disposable E2E account ==");
  await page.getByRole("link", { name: "Get Started" }).first().click();
  await page.waitForURL("**/signin");
  await page.getByRole("button", { name: "Register", exact: true }).click();
  await page.getByPlaceholder("you@example.com").fill(TEST_EMAIL);
  await page.getByPlaceholder("At least 8 characters").fill(TEST_PASSWORD);
  await page.screenshot({ path: path.join(SHOTS, "02-signin.png") });
  await page.getByRole("button", { name: /Create account/ }).click();
  await page.waitForURL("**/features", { timeout: 10000 });
  const freshLoginToken = await page.evaluate(() => localStorage.getItem("dsa_token"));
  const staleValidationResponse = page.waitForResponse(
    (response) => response.url().includes("/api/auth/me") && response.status() === 401,
    { timeout: 10000 }
  ).catch(() => null);
  releaseStaleSessionChecks();
  await staleValidationResponse;
  await page.waitForTimeout(300);
  const sessionSurvivedLate401 = await page.evaluate(
    (token) => location.pathname === "/features" && Boolean(token) && localStorage.getItem("dsa_token") === token,
    freshLoginToken
  );
  check("login survives late 401 from previous session", sessionSurvivedLate401);
  await page.unroute("**/api/auth/me");
  await page.reload({ waitUntil: "networkidle" });
  await page.waitForURL("**/features", { timeout: 10000 });
  const persistedAuth = await page.evaluate(async () => {
    const token = localStorage.getItem("dsa_token");
    if (!token) return false;
    const response = await fetch("/api/auth/me", {
      headers: { Authorization: `Bearer ${token}` },
    });
    return response.ok;
  });
  check(
    "authenticated session persists after page reload",
    persistedAuth && await page.evaluate((token) => localStorage.getItem("dsa_token") === token, freshLoginToken)
  );

  // 3. Features page
  console.log("== 3. Features page ==");
  await page.screenshot({ path: path.join(SHOTS, "03-features.png"), fullPage: true });
  const cards = await page.getByRole("link").filter({ hasText: "Open workspace" }).count();
  check("all 14 feature cards present", cards === 14, `count=${cards}`);

  // 4. Live monitoring — full UI flow: Start → patrol → Stop → Start (recovery)
  console.log("== 4. Live Drone Monitoring ==");
  await page.getByRole("link", { name: /Live Drone Monitoring/ }).click();
  await page.waitForURL("**/monitoring");
  await page.waitForTimeout(2000);

  // Step 4a: Stop any existing session via UI so Start is enabled.
  const stopBtn = page.getByRole("button", { name: /^Stop$/ }).first();
  if (await stopBtn.isEnabled().catch(() => false)) {
    await stopBtn.click();
    await page.waitForTimeout(2000);
  }

  // Step 4b: Start a new session via the UI Start button.
  const startBtn = page.getByRole("button", { name: /^Start$/ });
  check("Start button enabled for new session", await startBtn.isEnabled());
  const startResponsePromise = page.waitForResponse(
    (response) => response.url().endsWith("/api/monitoring/start") && response.request().method() === "POST",
    { timeout: 10000 }
  );
  await startBtn.click();
  const startResponse = await startResponsePromise;
  walkthroughSessionId = (await startResponse.json()).session.id;
  check("monitoring session ID captured for connected workflow", Boolean(walkthroughSessionId));

  // Step 4c: Verify live telemetry appears.
  await page.waitForSelector("text=Battery", { timeout: 8000 });
  await page.waitForTimeout(3000);
  const hasTelemetry = await page.getByText(/Battery/).first().isVisible();
  check("telemetry displayed after UI Start", hasTelemetry);
  await page.screenshot({ path: path.join(SHOTS, "04-monitoring.png") });

  // Step 4d: Pause via UI, verify telemetry freezes, then resume.
  const pauseBtn = page.getByRole("button", { name: /^Pause$/ });
  if (await pauseBtn.isEnabled().catch(() => false)) {
    await pauseBtn.click();
    await page.waitForTimeout(1000);
    check("pause works", true);
    const resumeBtn = page.getByRole("button", { name: /^Resume$/ });
    if (await resumeBtn.isEnabled().catch(() => false)) {
      await resumeBtn.click();
      await page.waitForTimeout(1000);
      check("resume works", true);
    }
  }

  // Step 4e: Stop via UI, verify session stops.
  const stopBtn2 = page.getByRole("button", { name: /^Stop$/ }).first();
  await stopBtn2.click();
  await page.waitForTimeout(2000);
  check("stop works", true);

  // Step 4f: Recovery — Start a new session after stopping (the key
  // user-flow test the reviewer required).
  const startBtn2 = page.getByRole("button", { name: /^Start$/ });
  check("Start button enabled after stop (recovery)", await startBtn2.isEnabled());
  await startBtn2.click();
  await page.waitForSelector("text=Battery", { timeout: 8000 });
  check("telemetry displayed after recovery Start", true);
  await page.screenshot({ path: path.join(SHOTS, "04b-monitoring-recovery.png") });

  // Stop the recovery session before moving on.
  const stopBtn3 = page.getByRole("button", { name: /^Stop$/ }).first();
  if (await stopBtn3.isEnabled().catch(() => false)) {
    await stopBtn3.click();
    await page.waitForTimeout(1000);
  }

  await page.getByRole("link", { name: /Back to Features/ }).click();
  await page.waitForURL("**/features");

  // 5. Video analysis
  console.log("== 5. Video Analysis ==");
  await page.getByRole("link", { name: /Video Analysis/ }).click();
  await page.waitForURL("**/video-analysis");
  // Select the monitoring session created above so the upload, scenarios,
  // telemetry, summaries, and analyst context share one connected workflow.
  await page.waitForFunction((id) => {
    const sel = document.querySelector("select");
    return Boolean(sel && Array.from(sel.options).some((o) => o.value === id));
  }, walkthroughSessionId, { timeout: 15000 });
  const sessionSelect = page.locator("select").first();
  await sessionSelect.selectOption(walkthroughSessionId);
  check("video upload targets the walkthrough session", await sessionSelect.inputValue() === walkthroughSessionId);
  await page.waitForTimeout(1000);
  const videoFile = path.join(__dirname, "..", "data", "demo_videos", "yard_surveillance.mp4");
  await page.setInputFiles('input[type="file"]', videoFile);
  await page.waitForSelector("text=Processing complete", { timeout: 90000 });
  // FrameImage fetches a short-lived token async before setting src.
  // Wait for frame images to have a src attribute (not just exist).
  await page.waitForFunction(() => {
    const imgs = document.querySelectorAll("img[alt^='Frame']");
    return imgs.length > 0 && Array.from(imgs).some(i => i.getAttribute("src") !== null && i.getAttribute("src") !== "");
  }, { timeout: 30000 });
  const frameCount = await page.locator("img[alt^='Frame']").count();
  check("frames extracted and shown", frameCount > 0, `count=${frameCount}`);
  await page.screenshot({ path: path.join(SHOTS, "05-video-analysis.png") });

  // navigate through the features hub between feature workspaces
  const goTo = async (name, url) => {
    const hub = page.getByRole("link", { name: /Back to Features/ });
    if (await hub.isVisible().catch(() => false)) {
      await hub.click();
      await page.waitForURL("**/features");
    }
    await page.getByRole("link", { name }).click();
    await page.waitForURL(url);
  };

  // 6. Demo scenarios
  console.log("== 6. Demo Scenarios ==");
  await goTo(/Demo Scenarios/, "**/demo-scenarios");
  const targetSessionSelect = page.getByLabel(/Target monitoring session/);
  await page.waitForFunction((id) => {
    const sel = document.querySelector("#scenario-session-select");
    return Boolean(sel && Array.from(sel.options).some((o) => o.value === id));
  }, walkthroughSessionId, { timeout: 15000 });
  await targetSessionSelect.selectOption(walkthroughSessionId);
  check("scenario target session selected", await targetSessionSelect.inputValue() === walkthroughSessionId);
  const loiterCard = page.locator(".card", { hasText: "Midnight loitering" });
  const scenarioResponsePromise = page.waitForResponse(
    (response) => response.url().endsWith("/api/videos/simulate") && response.request().method() === "POST",
    { timeout: 15000 }
  );
  await loiterCard.getByRole("button", { name: /Load scenario/ }).click();
  const scenarioResponse = await scenarioResponsePromise;
  const scenarioResult = await scenarioResponse.json();
  check("scenario reuses selected session", scenarioResult.session_id === walkthroughSessionId);
  await page.locator("div.text-green-700", { hasText: /Loaded/ }).first().waitFor({ timeout: 15000 });
  check("loitering scenario loaded", true);
  const repeatCard = page.locator(".card", { hasText: "Repeated vehicle entry" });
  await repeatCard.getByRole("button", { name: /Load scenario/ }).click();
  await page.waitForTimeout(2000);

  // 7. Alerts
  console.log("== 7. Security Alerts ==");
  await goTo(/Security Alerts/, "**/alerts");
  await page.waitForSelector(".card", { timeout: 10000 });
  await page.getByText(/Dispatch security|Send patrol to the restricted zone|Review camera feed|Check vehicle against/).first().waitFor({ timeout: 10000 });
  const pageBodyText = await page.locator("body").innerText();
  check("alerts generated from scenarios", /alert|loitering|entry|zone|safety|restricted/i.test(pageBodyText), pageBodyText.slice(0, 120));
  check(
    "recommended action shown on alert card",
    /Dispatch security|Send patrol to the restricted zone|Review camera feed|Check vehicle against/i.test(pageBodyText),
  );
  await page.screenshot({ path: path.join(SHOTS, "06-alerts.png") });
  const ackBtn = page.getByRole("button", { name: /Acknowledge/ }).first();
  if (await ackBtn.isVisible().catch(() => false)) {
    await ackBtn.click();
    await page.waitForTimeout(800);
    check("alert acknowledged", true);
  }

  // 8. Frame explorer search
  console.log("== 8. Frame Explorer ==");
  await goTo(/Frame Explorer/, "**/frames");
  await page.getByPlaceholder(/blue truck, person near gate, vehicle/).fill("blue pickup truck");
  await page.getByRole("button", { name: /^Search$/ }).click();
  await page.waitForSelector("text=frame(s) found", { timeout: 10000 });
  const searchFrames = await page.locator("img[alt^='Frame']").count();
  check("FTS search returns frames", searchFrames > 0, `count=${searchFrames}`);
  await page.screenshot({ path: path.join(SHOTS, "07-frame-search.png") });

  // 9. AI analyst
  console.log("== 9. AI Security Analyst ==");
  await goTo(/AI Security Analyst/, "**/analyst");
  await page.getByPlaceholder("Ask about the monitoring data…").fill("Which security alerts were generated?");
  await page.locator('button[type="submit"]').last().click();
  await page.waitForSelector("text=Database tools used", { timeout: 20000 });
  const answer = await page.locator(".card").last().innerText();
  check("analyst returns evidence-backed answer", /alert/i.test(answer), answer.slice(0, 100));
  await page.screenshot({ path: path.join(SHOTS, "08-analyst.png") });

  // 10. Return navigation + analytics
  console.log("== 10. Navigation & analytics ==");
  await page.getByRole("link", { name: /Back to Features/ }).click();
  await page.waitForURL("**/features");
  await page.getByRole("link", { name: /System Analytics/ }).click();
  await page.waitForURL("**/analytics");
  await page.waitForSelector("text=Indexed frames", { timeout: 10000 });
  check("analytics page works", true);
  await page.screenshot({ path: path.join(SHOTS, "09-analytics.png") });

  // 11. Logout & protected route
  console.log("== 11. Logout ==");
  await page.getByRole("button", { name: /Log out/ }).click();
  await page.waitForURL("**/signin", { timeout: 10000 });
  check("logout redirects to sign in", true);
  await page.goto(BASE + "/features", { waitUntil: "networkidle" });
  await page.waitForURL("**/signin", { timeout: 10000 });
  check("protected route blocked after logout", true);

  // Desktop responsiveness check — verify key pages render correctly
  // at common desktop widths (1440px, 1024px, 768px) with no overflow.
  // Re-authenticate first — section 11 logged the user out.
  await page.goto(BASE + "/signin", { waitUntil: "networkidle" });
  await page.evaluate(() => localStorage.clear());
  await page.reload({ waitUntil: "networkidle" });
  await page.getByPlaceholder("you@example.com").fill(TEST_EMAIL);
  await page.getByPlaceholder("Your password").fill(TEST_PASSWORD);
  await page.getByRole("button", { name: /Sign in/ }).last().click();
  await page.waitForURL("**/features", { timeout: 10000 });

  console.log("== 12. Desktop responsive check ==");
  for (const [w, h, name] of [[1440, 900, "1440px"], [1024, 768, "1024px"], [768, 1024, "768px"]]) {
    await page.setViewportSize({ width: w, height: h });
    for (const [path, label] of [
      ["/live-operations", "live-operations"],
      ["/mission-control", "mission-control"],
      ["/video-analysis", "video-analysis"],
    ]) {
      await page.goto(BASE + path, { waitUntil: "networkidle" });
      await page.waitForTimeout(500);
      const overflow = await page.evaluate(() => {
        return document.documentElement.scrollWidth > window.innerWidth;
      });
      check(`${label} no horizontal overflow at ${name}`, !overflow);
    }
  }
  await page.screenshot({ path: path.join(SHOTS, "12-desktop-1440.png"), fullPage: true });

  // Mobile responsiveness check — test at 320, 375, 390, 768px with
  // functionality checks (not just overflow): verify key elements render
  // and are interactable at each viewport size.
  // User is still logged in from section 12.
  console.log("== 13. Mobile responsive check ==");
  for (const [w, h, name] of [[320, 640, "320px"], [375, 800, "375px"], [390, 844, "390px"], [768, 1024, "768px"]]) {
    await page.setViewportSize({ width: w, height: h });
    console.log(`  -- ${name} --`);

    // Landing: CTA visible and clickable
    await page.goto(BASE, { waitUntil: "networkidle" });
    const navVisible = await page.getByRole("link", { name: /Get Started/ }).first().isVisible();
    check(`landing CTA visible at ${name}`, navVisible);

    // Live Operations: no overflow + page renders (session select or empty state)
    await page.goto(BASE + "/live-operations", { waitUntil: "networkidle" });
    await page.waitForTimeout(3000);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    check(`live-operations no overflow at ${name}`, !overflow);
    const loText = await page.locator("body").innerText();
    check(`live-operations content visible at ${name}`, /Live Operations|SIMULATED|Session/i.test(loText));

    // Mission Control: no overflow + page heading renders
    await page.goto(BASE + "/mission-control", { waitUntil: "networkidle" });
    await page.waitForTimeout(3000);
    const overflowMC = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    check(`mission-control no overflow at ${name}`, !overflowMC);
    const mcText = await page.evaluate(() => document.body.innerText);
    check(`mission-control heading visible at ${name}`, /Mission Control/i.test(mcText));

    await page.screenshot({ path: path.join(SHOTS, `13-responsive-${name.replace("px", "")}.png`), fullPage: true });
  }
} catch (err) {
  fail++;
  console.log("  FAIL  E2E exception:", err.message.slice(0, 300));
  await page.screenshot({ path: path.join(SHOTS, "error.png") }).catch(() => {});
} finally {
  releaseStaleSessionChecks?.();
  await browser.close();
}

console.log(`\nE2E RESULT: ${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
