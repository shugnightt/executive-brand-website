import { chromium } from "@playwright/test";
import { mkdir, mkdtemp, rename, rm, writeFile } from "node:fs/promises";
import { resolve } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { previewUrl, renderModes, sectionShots, shotNames, viewports } from "./scenarios.mjs";

const mode = process.env.MODE || "webgl";
const captureDir = process.env.CAPTURE_DIR || "current";
const baseUrl = process.env.BASE_URL || previewUrl;
const fallbackExecutable = process.env.HS;

if (!renderModes.includes(mode) || !["current", "baseline"].includes(captureDir)) {
  console.error("Use MODE=webgl or fallback and CAPTURE_DIR=current or baseline.");
  process.exit(2);
}

const visualDir = resolve("tests", "visual");
const outputDir = resolve(visualDir, captureDir, mode);
const stagingRoot = resolve(visualDir, "current");
await mkdir(stagingRoot, { recursive: true });
const stagingDir = await mkdtemp(resolve(stagingRoot, ".capture-"));

const expectedState = mode === "webgl" ? "ready" : "fallback";
const launchOptions = mode === "webgl"
  ? { channel: process.env.CHROME_CHANNEL || "chrome", args: ["--enable-unsafe-swiftshader"] }
  : {
      executablePath: fallbackExecutable,
      channel: fallbackExecutable ? undefined : process.env.CHROME_CHANNEL,
      args: ["--disable-webgl", "--disable-webgl2"],
    };

const log = (message) => console.log(`${mode} ${message}`);
const scrollToTop = (page) => page.evaluate(() => window.scrollTo(0, 0));
const scrollToSection = (page, id) => page.locator(`#${id}`)
  .evaluate((element) => element.scrollIntoView({ block: "start" }));

let browser;
try {
  browser = await chromium.launch({ ...launchOptions, headless: true, timeout: 20000 });
  const summary = {
    mode,
    baseUrl,
    browserVersion: browser.version(),
    capturedAt: new Date().toISOString(),
    viewports: [],
  };

  for (const viewport of viewports) {
    const dir = resolve(stagingDir, viewport.name);
    await mkdir(dir);
    const page = await browser.newPage({
      viewport: { width: viewport.width, height: viewport.height },
      reducedMotion: "reduce",
    });
    page.setDefaultTimeout(15000);
    log(`${viewport.name}: open page`);

    const response = await page.goto(baseUrl, { timeout: 30000, waitUntil: "domcontentloaded" });
    if (!response?.ok()) throw new Error(`Could not load ${baseUrl}: HTTP ${response?.status() ?? "unknown"}`);
    await page.evaluate(() => document.fonts.ready.then(() => undefined));
    await page.waitForFunction((state) => {
      const scenes = Array.from(document.querySelectorAll("[data-render-state]"));
      return scenes.length === 2 && scenes.every((element) => element.getAttribute("data-render-state") === state);
    }, expectedState);

    const shot = async (name) => {
      await page.screenshot({ path: resolve(dir, `${name}.png`) });
      log(`${viewport.name}: ${name}`);
    };

    await scrollToTop(page);
    await sleep(500);
    await shot("01-start");

    for (const { name, id, settleMs } of sectionShots) {
      await scrollToSection(page, id);
      await sleep(settleMs);
      await shot(name);
    }

    await scrollToTop(page);
    await sleep(400);
    await page.getByRole("button", { name: "Открыть меню" }).click();
    await page.locator('#site-menu[aria-hidden="false"]').waitFor();
    await sleep(900);
    await shot("07-menu-open");
    await page.keyboard.press("Escape");
    await page.locator('#site-menu[aria-hidden="true"]').waitFor({ state: "attached" });
    await sleep(600);

    await scrollToSection(page, "international");
    await sleep(800);
    // The historical fallback reference has no selected city: only WebGL displays markers.
    if (mode === "webgl") {
      await page.locator('[data-city="tokyo"]').click();
      await page.getByRole("heading", { name: "Токио", exact: true }).waitFor();
    }
    await sleep(1800);
    await shot("08-city-tokyo");

    const metrics = await page.evaluate(() => {
      const renderStates = Array.from(document.querySelectorAll("[data-render-state]"))
        .map((element) => element.getAttribute("data-render-state"));
      const resources = performance.getEntriesByType("resource").map((resource) => ({
        name: resource.name.split("/").slice(-2).join("/"),
        initiatorType: resource.initiatorType,
        duration: Math.round(resource.duration),
        transferSize: resource.transferSize || 0,
      }));
      return {
        title: document.title,
        bodyTextLength: document.body.innerText.length,
        elements: document.querySelectorAll("*").length,
        canvases: document.querySelectorAll("canvas").length,
        renderStates,
        resourceCount: resources.length,
        totalTransferSize: resources.reduce((sum, resource) => sum + resource.transferSize, 0),
        resources,
      };
    });

    summary.viewports.push({ ...viewport, metrics });
    await page.close();
  }

  await writeFile(resolve(stagingDir, "summary.json"), JSON.stringify(summary, null, 2), "utf8");
  await mkdir(outputDir, { recursive: true });
  await rm(resolve(outputDir, "summary.json"), { force: true });
  for (const { name } of viewports) {
    await mkdir(resolve(outputDir, name), { recursive: true });
    for (const shotName of shotNames) {
      const filename = `${shotName}.png`;
      await rename(resolve(stagingDir, name, filename), resolve(outputDir, name, filename));
    }
  }
  await rename(resolve(stagingDir, "summary.json"), resolve(outputDir, "summary.json"));
  log(`Saved ${viewports.length * shotNames.length} screenshots to ${outputDir}`);
} finally {
  await browser?.close();
  await rm(stagingDir, { recursive: true, force: true });
}
