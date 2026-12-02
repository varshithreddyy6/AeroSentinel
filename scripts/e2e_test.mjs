/**
 * End-to-end browser test (Playwright) of the complete user journey:
 * landing -> sign in -> features -> monitoring -> video analysis ->
 * scenarios -> alerts -> frame search -> AI analyst -> navigation -> logout.
 *
 * Requires: backend on :8000 and frontend on :5173.
 * Run: node scripts/e2e_test.mjs
 */
import { chromium } from "playwright";
import path from "path";
import { fileURLToPath } from "url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const BASE = process.env.E2E_BASE || "http://127.0.0.1:5173";
const SHOTS = path.join(__dirname, "..", "recordings", "screenshots");

let pass = 0;
let fail = 0;
const check = (name, ok, detail = "") => {
  if (ok) {
    pass++;
    console.log(`  PASS  ${name}`);
  } else {
    fail++;
    console.log(`  FAIL  ${name} ${detail}`);
  }
};

const browser = await chromium.launch();
const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
const page = await context.newPage();
page.on("console", (m) => {
  if (m.type() === "error") console.log("  [browser error]", m.text().slice(0, 200));
});
page.on("response", (r) => {
  if (r.status() === 401 || r.status() >= 500) {
    console.log(`  [HTTP ${r.status()}] ${r.request().method()} ${r.url()}`);
  }
});

try {
  // 1. Landing page
  console.log("== 1. Landing page ==");
  await page.goto(BASE, { waitUntil: "networkidle" });
  await page.screenshot({ path: path.join(SHOTS, "01-landing.png"), fullPage: true });
  check("landing headline", await page.getByText("Intelligent Security.").isVisible());
  check("get started CTA", await page.getByRole("link", { name: "Get Started" }).first().isVisible());

  // 2. Sign in
  console.log("== 2. Sign in ==");
  await page.getByRole("link", { name: "Get Started" }).first().click();
  await page.waitForURL("**/signin");
  await page.getByPlaceholder("you@example.com").fill("demo@flytbase.dev");
  await page.getByPlaceholder("Your password").fill("password123");
  await page.screenshot({ path: path.join(SHOTS, "02-signin.png") });
  await page.getByRole("button", { name: /Sign in/ }).last().click();
  await page.waitForURL("**/features", { timeout: 10000 });

  // 3. Features page
  console.log("== 3. Features page ==");
  await page.screenshot({ path: path.join(SHOTS, "03-features.png"), fullPage: true });
  const cards = await page.getByRole("link").filter({ hasText: "Open workspace" }).count();
  check("feature cards present", cards >= 12, `count=${cards}`);

  // 4. Live monitoring
  console.log("== 4. Live Drone Monitoring ==");
  await page.getByRole("link", { name: /Live Drone Monitoring/ }).click();
  await page.waitForURL("**/monitoring");
  // stop any leftover session from earlier sessions, then start fresh
  const stopBtn = page.getByRole("button", { name: /^Stop$/ }).first();
  if (await stopBtn.isEnabled().catch(() => false)) {
    await stopBtn.click();
    await page.waitForTimeout(1000);
  }
  await page.getByRole("button", { name: /^Start$/ }).click();
  await page.waitForSelector("text=Live telemetry", { timeout: 8000 });
  await page.waitForTimeout(4000);
  const hasTelemetry = await page.getByText(/Battery/).first().isVisible();
  check("telemetry displayed", hasTelemetry);
  await page.screenshot({ path: path.join(SHOTS, "04-monitoring.png") });
  await page.getByRole("button", { name: /^Stop$/ }).click();
  await page.waitForTimeout(500);
  await page.getByRole("link", { name: /Back to Features/ }).click();
  await page.waitForURL("**/features");

  // 5. Video analysis
  console.log("== 5. Video Analysis ==");
  await page.getByRole("link", { name: /Video Analysis/ }).click();
  await page.waitForURL("**/video-analysis");
  const videoFile = path.join(__dirname, "..", "data", "demo_videos", "yard_surveillance.mp4");
  await page.setInputFiles('input[type="file"]', videoFile);
  await page.waitForSelector("text=Processing complete", { timeout: 90000 });
  await page.waitForSelector("img[alt^='Frame']", { timeout: 15000 });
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
  const loiterCard = page.locator(".card", { hasText: "Midnight loitering" });
  await loiterCard.getByRole("button", { name: /Load scenario/ }).click();
  await page.locator("div.text-green-700", { hasText: /Loaded/ }).first().waitFor({ timeout: 15000 });
  check("loitering scenario loaded", true);
  const repeatCard = page.locator(".card", { hasText: "Repeated vehicle entry" });
  await repeatCard.getByRole("button", { name: /Load scenario/ }).click();
  await page.waitForTimeout(2000);

  // 7. Alerts
  console.log("== 7. Security Alerts ==");
  await goTo(/Security Alerts/, "**/alerts");
  await page.waitForSelector(".card", { timeout: 10000 });
  const alertText = await page.locator(".card").first().innerText();
  check("alerts generated from scenarios", /alert|Alert|loitering|entry|zone|safety/i.test(alertText), alertText.slice(0, 80));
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

  // Mobile responsiveness check
  console.log("== 12. Responsive check ==");
  await page.setViewportSize({ width: 375, height: 800 });
  await page.goto(BASE, { waitUntil: "networkidle" });
  const navVisible = await page.getByRole("link", { name: /Get Started/ }).first().isVisible();
  check("landing usable at 375px", navVisible);
  await page.screenshot({ path: path.join(SHOTS, "10-landing-mobile.png"), fullPage: true });
} catch (err) {
  fail++;
  console.log("  FAIL  E2E exception:", err.message.slice(0, 300));
  await page.screenshot({ path: path.join(SHOTS, "error.png") }).catch(() => {});
} finally {
  await browser.close();
}

console.log(`\nE2E RESULT: ${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
