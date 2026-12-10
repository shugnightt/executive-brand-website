/** Production-only browser smoke: no HTTP, redirects, third-party origins or writes. */
import { chromium } from "@playwright/test";
import { PRODUCTION_ORIGIN, isAllowedProductionRequest } from "./promotion_network_guard.mjs";

const origin = PRODUCTION_ORIGIN;
const scenes = [
  { name: "webgl", args: ["--enable-unsafe-swiftshader"], expected: "ready" },
  { name: "fallback", args: ["--disable-webgl", "--disable-webgl2"], expected: "fallback" },
];
const ids = ["profile", "directions", "projects", "expertise", "recognition", "experience", "international", "contacts"];

for (const scene of scenes) {
  const browser = await chromium.launch({ headless: true, channel: process.env.CHROME_CHANNEL || undefined, args: scene.args });
  try {
    const context = await browser.newContext({ baseURL: `${origin}/`, viewport: { width: 1440, height: 900 },
      reducedMotion: "reduce", serviceWorkers: "block" });
    let blocked = 0;
    await context.route("**/*", async (route) => {
      const request = route.request();
      if (!isAllowedProductionRequest(request.url(), request.method(), request.redirectedFrom() !== null)) {
        blocked++; await route.abort(); return;
      }
      const response = await route.fetch({ maxRedirects: 0 });
      if (response.status() >= 300 && response.status() < 400) {
        blocked++; await route.abort(); return;
      }
      await route.fulfill({ response });
    });
    await context.routeWebSocket("**/*", async (socket) => { blocked++; await socket.close(); });
    const page = await context.newPage();
    const response = await page.goto("/", { waitUntil: "domcontentloaded", timeout: 30000 });
    if (!response?.ok() || new URL(page.url()).origin !== origin) throw new Error("production page origin or response is invalid");
    await page.getByRole("heading", { level: 1 }).waitFor({ state: "visible" });
    for (const id of ids) if (await page.locator(`#${id}`).count() !== 1) throw new Error(`missing section: ${id}`);
    const menuButton = page.getByRole("button", { name: "Открыть меню" });
    const menu = page.locator("#site-menu");
    const background = menu.locator("xpath=../*[not(@id='site-menu')]");
    const inert = () => background.evaluateAll((elements) => elements.map((el) => el.inert));
    const initial = await inert();
    if (!initial.length) throw new Error("production menu background is missing");
    for (let attempt = 0; attempt < 30 && await menu.getAttribute("aria-hidden") !== "false"; attempt++) {
      await menuButton.click(); await page.waitForTimeout(500);
    }
    if (await menu.getAttribute("aria-hidden") !== "false") throw new Error("production menu did not open");
    if (!(await inert()).every(Boolean)) throw new Error("production menu background is not inert");
    await page.keyboard.press("Escape");
    await page.waitForFunction(() => document.querySelector("#site-menu")?.getAttribute("aria-hidden") === "true");
    if (JSON.stringify(await inert()) !== JSON.stringify(initial)) throw new Error("production menu did not restore the page");
    await page.locator("#international").scrollIntoViewIfNeeded();
    await page.waitForFunction((expected) => {
      const states = [...document.querySelectorAll("[data-render-state]")].map((el) => el.getAttribute("data-render-state"));
      return states.length === 2 && states.every((state) => state === expected);
    }, scene.expected, { timeout: 15000 });
    await page.locator("#international").getByRole("group", { name: "Выбор города" }).getByRole("button", { name: /Токио/ }).click();
    await page.locator("#international").getByRole("heading", { name: "Токио", exact: true }).waitFor({ state: "visible" });
    if (blocked || new URL(page.url()).origin !== origin) throw new Error("production browser attempted to leave the allowed HTTPS origin");
    await context.close();
    console.log(`Production browser smoke passed: ${scene.name}`);
  } finally {
    await browser.close();
  }
}
