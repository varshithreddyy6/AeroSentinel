// Screen recording for the AeroSentinel demo (v5 — comprehensive, paced).
// Records a full guided walkthrough of every page and workflow via
// Playwright's built-in video recording (ffmpeg-backed, headless).
//
// Pacing is deliberate and generous (~4:10 target) so the video length
// matches the voiceover, keeping narration synchronized to the on-screen
// actions. Each step is wrapped in try/catch so a single failure never
// aborts the whole recording. Feature pages are navigated via direct goto()
// to avoid sticky-header click interception.
//
// Requires: backend on :8000, frontend on :5173.
// Output: recordings/demo_recording.webm (video-only).
import { chromium } from "playwright";
import path from "path";
import fs from "fs";
import { fileURLToPath } from "url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const PROJECT_ROOT = path.join(__dirname, "..");
const BASE = process.env.E2E_BASE || "http://127.0.0.1:5173";
const OUT_DIR = path.join(PROJECT_ROOT, "recordings");
const OUT = path.join(OUT_DIR, "demo_recording.webm");
const LOG = path.join(OUT_DIR, "recording_progress.log");

const CREDS = { email: "demo@flytbase.dev", password: "password123" };

fs.mkdirSync(OUT_DIR, { recursive: true });
fs.writeFileSync(LOG, "");
const log = (s) => {
  const line = `[${new Date().toISOString()}] ${s}`;
  console.log(line);
  fs.appendFileSync(LOG, line + "\n");
};
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

async function clickSafe(locator) {
  await locator.scrollIntoViewIfNeeded({ block: "center" }).catch(() => {});
  await locator.click({ force: true }).catch(() => {});
}

async function main() {
  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext({
    viewport: { width: 1440, height: 900 },
    recordVideo: { dir: OUT_DIR, size: { width: 1440, height: 900 } },
  });
  const page = await context.newPage();

  const step = async (name, fn) => {
    log(`== ${name} ==`);
    try { await fn(); }
    catch (e) { log(`   (step warning: ${e.message.split("\n")[0]})`); }
  };

  try {
    // 0. PROCESS — development walkthrough (prompts, thinking, AI tool usage)
    await step("0. Development process", async () => {
      await page.goto(BASE + "/process.html", { waitUntil: "networkidle", timeout: 20000 });
      await wait(6000);
      await page.screenshot({ path: path.join(OUT_DIR, "proc-01-process.png") });
      // Slow scroll through the process steps so each prompt/concept is visible
      await page.evaluate(async () => {
        const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
        const steps = document.querySelectorAll(".step");
        for (const s of Array.from(steps)) { s.scrollIntoView({ behavior: "smooth", block: "start" }); await sleep(9000); }
        window.scrollTo(0, 0); await sleep(1500);
      });
      await wait(4000);
    });

    // 1. Landing page — slow scroll to showcase the full design (intro)
    await step("1. Landing page", async () => {
      await page.goto(BASE + "/", { waitUntil: "networkidle", timeout: 30000 });
      await wait(9000);
      await page.screenshot({ path: path.join(OUT_DIR, "v5-01-landing.png") });
      await page.evaluate(async () => {
        const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
        for (let y = 0; y < document.body.scrollHeight; y += 400) { window.scrollTo(0, y); await sleep(1100); }
        window.scrollTo(0, 0); await sleep(1200);
      });
      await wait(7000);
    });

    // 2. Sign in — fill credentials, submit, arrive at features hub
    await step("2. Sign in", async () => {
      await page.goto(BASE + "/signin", { waitUntil: "networkidle", timeout: 20000 });
      await wait(6000);
      await page.fill('input[type="email"]', CREDS.email);
      await wait(1500);
      await page.fill('input[type="password"]', CREDS.password);
      await wait(1500);
      await page.screenshot({ path: path.join(OUT_DIR, "v5-02-signin.png") });
      await page.locator('button[type="submit"]').click();
      await page.waitForURL("**/features", { timeout: 15000 });
      await wait(6000);
      await page.screenshot({ path: path.join(OUT_DIR, "v5-03-features-arrival.png") });
    });

    // 3. Features hub — slow scroll through all 12 feature cards
    await step("3. Features hub", async () => {
      await page.evaluate(async () => {
        const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
        const cards = document.querySelectorAll("a.card");
        for (const c of Array.from(cards)) { c.scrollIntoView({ behavior: "smooth" }); await sleep(1800); }
        window.scrollTo(0, 0); await sleep(1200);
      });
      await wait(7000);
    });

    // 4. Live drone monitoring — start, let telemetry stream, stop
    await step("4. Live drone monitoring", async () => {
      await page.goto(BASE + "/monitoring", { waitUntil: "networkidle", timeout: 20000 });
      await wait(5000);
      await page.screenshot({ path: path.join(OUT_DIR, "v5-04-monitoring.png") });
      await clickSafe(page.getByRole("button", { name: /^Start$/ }).first());
      await wait(12000);
      await page.screenshot({ path: path.join(OUT_DIR, "v5-04b-monitoring-live.png") });
      await clickSafe(page.getByRole("button", { name: /^Stop$/ }).first());
      await wait(6000);
    });

    // 5. Demo scenarios — load three realistic scenarios
    await step("5. Demo scenarios", async () => {
      await page.goto(BASE + "/demo-scenarios", { waitUntil: "networkidle", timeout: 20000 });
      await wait(5000);
      await page.screenshot({ path: path.join(OUT_DIR, "v5-05-scenarios.png") });
      const loadButtons = page.getByRole("button", { name: /Load scenario/ });
      const count = await loadButtons.count();
      for (let i = 0; i < Math.min(3, count); i++) {
        await clickSafe(loadButtons.nth(i));
        await wait(5000);
        await page.screenshot({ path: path.join(OUT_DIR, `v5-05b-scenario-${i + 1}.png`) });
      }
      await wait(6000);
    });

    // 6. Video analysis — upload, wait for processing, show extracted frames
    await step("6. Video analysis", async () => {
      await page.goto(BASE + "/video-analysis", { waitUntil: "networkidle", timeout: 20000 });
      await wait(5000);
      await page.screenshot({ path: path.join(OUT_DIR, "v5-06a-video-upload.png") });
      const videoFile = path.join(PROJECT_ROOT, "data", "demo_videos", "yard_surveillance.mp4");
      await page.setInputFiles('input[type="file"]', videoFile);
      await page.waitForSelector("text=Processing complete", { timeout: 90000 });
      await wait(8000);
      await page.screenshot({ path: path.join(OUT_DIR, "v5-06b-video-frames.png") });
    });

    // 7. Frame explorer + FTS search — show frames, search "vehicle"
    await step("7. Frame explorer & FTS search", async () => {
      await page.goto(BASE + "/frames", { waitUntil: "networkidle", timeout: 20000 });
      await wait(10000);
      await page.screenshot({ path: path.join(OUT_DIR, "v5-07a-frames.png") });
      const searchInput = page.locator('input[placeholder*="search"], input[placeholder*="Search"], input[type="search"]').first();
      if (await searchInput.count()) {
        await searchInput.fill("vehicle");
        await wait(2000);
        await clickSafe(page.getByRole("button", { name: /Search|Find|Query/ }).first());
        await wait(10000);
        await page.screenshot({ path: path.join(OUT_DIR, "v5-07b-frames-search.png") });
      }
      await wait(6000);
    });

    // 8. Security alerts — browse the ranked alert list
    await step("8. Security alerts", async () => {
      await page.goto(BASE + "/alerts", { waitUntil: "networkidle", timeout: 20000 });
      await wait(8000);
      await page.screenshot({ path: path.join(OUT_DIR, "v5-08-alerts.png") });
      await page.evaluate(async () => {
        const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
        for (let y = 0; y < document.body.scrollHeight; y += 400) { window.scrollTo(0, y); await sleep(700); }
        window.scrollTo(0, 0); await sleep(600);
      });
      await wait(4000);
    });

    // 9. AI security analyst — ask a context question, read the answer
    await step("9. AI security analyst", async () => {
      await page.goto(BASE + "/analyst", { waitUntil: "networkidle", timeout: 20000 });
      await wait(5000);
      await page.screenshot({ path: path.join(OUT_DIR, "v5-09a-analyst.png") });
      const chatInput = page.locator("textarea, input[type=\"text\"]").last();
      if (await chatInput.count()) {
        await chatInput.fill("What objects were detected and were there any alerts?");
        await wait(2000);
        await clickSafe(page.getByRole("button", { name: /Send|Submit|Ask/ }).first());
        await wait(12000);
        await page.screenshot({ path: path.join(OUT_DIR, "v5-09b-analyst-answer.png") });
      }
      await wait(6000);
    });

    // 9b. Scalability — benchmark results page (matches part_scale narration)
    await step("9b. Scalability benchmark", async () => {
      await page.goto(BASE + "/scalability.html", { waitUntil: "networkidle", timeout: 20000 });
      await wait(8000);
      await page.screenshot({ path: path.join(OUT_DIR, "v5-09c-scalability.png") });
      await page.evaluate(async () => {
        const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
        const rows = document.querySelectorAll("tbody tr");
        for (const r of Array.from(rows)) { r.scrollIntoView({ behavior: "smooth", block: "center" }); await sleep(3500); }
      });
      await wait(4000);
    });

    // 10. Video summarization — show generated summaries
    await step("10. Video summarization", async () => {
      await page.goto(BASE + "/summaries", { waitUntil: "networkidle", timeout: 20000 });
      await wait(8000);
      await page.screenshot({ path: path.join(OUT_DIR, "v5-10-summaries.png") });
    });

    // 11. Analytics — aggregate metrics
    await step("11. Analytics", async () => {
      await page.goto(BASE + "/analytics", { waitUntil: "networkidle", timeout: 20000 });
      await wait(10000);
      await page.screenshot({ path: path.join(OUT_DIR, "v5-11-analytics.png") });
    });

    // 12. System info — backend health & configuration
    await step("12. System info", async () => {
      await page.goto(BASE + "/system", { waitUntil: "networkidle", timeout: 20000 });
      await wait(10000);
      await page.screenshot({ path: path.join(OUT_DIR, "v5-12-system.png") });
    });

    // 13. Events + event summaries
    await step("13. Events & event summaries", async () => {
      await page.goto(BASE + "/events", { waitUntil: "networkidle", timeout: 20000 });
      await wait(6000);
      await page.screenshot({ path: path.join(OUT_DIR, "v5-13-events.png") });
      await page.goto(BASE + "/event-summaries", { waitUntil: "networkidle", timeout: 20000 });
      await wait(6000);
      await page.screenshot({ path: path.join(OUT_DIR, "v5-14-event-summaries.png") });
    });

    // 14. Logout — return to sign-in
    await step("14. Logout", async () => {
      await page.goto(BASE + "/features", { waitUntil: "networkidle", timeout: 20000 });
      await wait(4000);
      await clickSafe(page.getByRole("button", { name: /Log out/ }).first());
      await page.waitForURL("**/signin", { timeout: 10000 });
      await wait(4000);
      await page.screenshot({ path: path.join(OUT_DIR, "v5-15-logout.png") });
    });

    // 15. Closing — return to the landing page
    await step("15. Closing — landing page", async () => {
      await page.goto(BASE + "/", { waitUntil: "networkidle", timeout: 20000 });
      await wait(8000);
      await page.screenshot({ path: path.join(OUT_DIR, "v5-16-closing.png") });
    });

    log("All steps complete.");
  } finally {
    // Close the context FIRST — this finalizes the webm (writes the
    // end-of-stream / moov atom). saveAs() BEFORE close captures an
    // incomplete video ("File ended prematurely", ~60% of the duration).
    try {
      await context.close();
    } catch (e) {
      log("context.close warning: " + e.message.split("\n")[0]);
    }
    try {
      const video = await page.video();
      if (video) {
        await video.saveAs(OUT);
        log("Video saved to: " + OUT);
      } else {
        log("saveAs warning: no video object available");
      }
    } catch (e) {
      log("saveAs warning: " + e.message.split("\n")[0]);
    }
    await browser.close().catch(() => {});
  }
}

main().catch((err) => {
  log("Recording FAILED: " + err.message);
  console.error(err);
  process.exit(1);
});
