/**
 * Authenticated responsive smoke check for the five main/public routes.
 * Requires the backend and Vite server to be running. Creates a one-run
 * disposable account through the local API; it never prints the password or
 * access token. Set E2E_BASE and API_BASE to use non-default local ports.
 */
import { randomUUID } from "node:crypto";
import { chromium } from "playwright";

const BASE = process.env.E2E_BASE || "http://127.0.0.1:5173";
const API_BASE = process.env.API_BASE || "http://127.0.0.1:8000";
const email = `responsive-${randomUUID()}@example.com`;
const password = `Responsive-${randomUUID()}-7q`;

const register = await fetch(`${API_BASE}/api/auth/register`, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ email, password }),
});
if (register.status !== 201) {
  throw new Error(`Disposable responsive-test registration failed: HTTP ${register.status}`);
}
const { access_token: token } = await register.json();
if (!token) throw new Error("Registration response did not include an access token");

const browser = await chromium.launch({
  ...(process.env.E2E_CHROMIUM_EXECUTABLE_PATH
    ? { executablePath: process.env.E2E_CHROMIUM_EXECUTABLE_PATH }
    : {}),
  ...(process.env.E2E_CHROMIUM_ARGS
    ? { args: JSON.parse(process.env.E2E_CHROMIUM_ARGS) }
    : {}),
});
const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
await context.addInitScript((accessToken) => {
  localStorage.setItem("dsa_token", accessToken);
}, token);
const page = await context.newPage();
const widths = [375, 768, 1024, 1440];
const routes = [
  { path: "/", label: "landing", selector: "h1", public: true },
  { path: "/live-operations", label: "live-operations", selector: "h1" },
  { path: "/mission-control", label: "mission-control", selector: "h1" },
  { path: "/video-analysis", label: "video-analysis", selector: "h1" },
  { path: "/scalability.html", label: "scalability", selector: "h1", public: true },
];
let passed = 0;
try {
  for (const route of routes) {
    for (const [index, width] of widths.entries()) {
      await page.setViewportSize({ width, height: 900 });
      if (index === 0) {
        await page.goto(`${BASE}${route.path}`, { waitUntil: "domcontentloaded", timeout: 30000 });
        await page.locator(route.selector).first().waitFor({ state: "visible", timeout: 20000 });
      }
      if (new URL(page.url()).pathname !== route.path) {
        throw new Error(`Unexpected route at ${route.label} ${width}px: ${page.url()}`);
      }
      if (route.path === "/" && width === 375) {
        await page.getByRole("link", { name: "Get Started", exact: true })
          .first().waitFor({ state: "visible", timeout: 10000 });
      }
      const dimensions = await page.evaluate(() => ({
        viewport: window.innerWidth,
        document: document.documentElement.scrollWidth,
        body: document.body.scrollWidth,
      }));
      if (dimensions.document > width + 1 || dimensions.body > width + 1) {
        throw new Error(`Horizontal overflow at ${route.label} ${width}px: ${JSON.stringify(dimensions)}`);
      }
      passed++;
      console.log(`PASS ${route.label} ${width}px (document ${dimensions.document}px)`);
    }
  }
} finally {
  await context.close();
  await browser.close();
}
console.log(`Responsive audit: ${passed}/20 route-viewport checks passed.`);
