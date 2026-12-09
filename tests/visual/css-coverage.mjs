import { chromium } from "@playwright/test";
import { mkdir, writeFile } from "node:fs/promises";
import { resolve } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { previewUrl, sectionShots, viewports } from "./scenarios.mjs";

const baseUrl = process.env.BASE_URL || previewUrl;
const reportDir = resolve("tests", "visual", "report");
const reportPath = resolve(reportDir, "css-coverage.json");
const results = new Map();
const sections = [
  "profile",
  ...sectionShots.map(({ id }) => id),
  "experience",
  "contacts",
];

const scrollToTop = (page) => page.evaluate(() => window.scrollTo(0, 0));
const scrollToSection = (page, id) => page.locator(`#${id}`)
  .evaluate((element) => element.scrollIntoView({ block: "start" }));

async function collect(page, state) {
  // Inspect the browser's parsed selectors, including grouped rules inside @media and @supports.
  // Try the originating element of common pseudo-elements and interaction pseudo-classes as well.
  const selectors = await page.evaluate(() => {
    const matchesElement = (selector) => {
      try {
        return Boolean(document.querySelector(selector));
      } catch {
        return false;
      }
    };
    const hits = new Map();
    const inspect = (rules) => {
      for (const rule of rules) {
        if (rule instanceof CSSStyleRule) {
          const selector = rule.selectorText;
          const origin = selector
            .replace(/::[a-z-]+/g, "")
            .replace(/:(before|after|focus-visible|focus-within|hover|active|visited|target|any-link|focus)\b/g, "")
            .trim();
          const matches = matchesElement(selector) || Boolean(origin && matchesElement(origin));
          hits.set(selector, hits.get(selector) || matches);
        }
        if (rule.cssRules) inspect(rule.cssRules);
      }
    };

    for (const sheet of document.styleSheets) {
      let rules;
      try {
        rules = sheet.cssRules;
      } catch {
        // Browsers restrict CSSOM access to cross-origin stylesheets.
        continue;
      }
      inspect(rules);
    }
    return [...hits];
  });

  if (selectors.length === 0) throw new Error("No readable stylesheet rules found.");
  for (const [selector, matches] of selectors) {
    if (!results.has(selector)) results.set(selector, []);
    if (matches) results.get(selector).push(state);
  }
  console.log(state);
}

const browser = await chromium.launch({
  channel: process.env.CHROME_CHANNEL || "chrome",
  args: ["--enable-unsafe-swiftshader"],
  headless: true,
});

try {
  for (const viewport of viewports) {
    const page = await browser.newPage({
      viewport: { width: viewport.width, height: viewport.height },
      reducedMotion: "reduce",
    });
    page.setDefaultTimeout(15000);
    const response = await page.goto(baseUrl, { waitUntil: "load" });
    if (!response?.ok()) throw new Error(`Could not load ${baseUrl}: HTTP ${response?.status() ?? "unknown"}`);
    await page.waitForFunction(() => {
      const scenes = Array.from(document.querySelectorAll("[data-render-state]"));
      return scenes.length === 2 && scenes.every((element) => element.getAttribute("data-render-state") !== "loading");
    });
    const collectState = async (name) => {
      await sleep(400);
      await collect(page, `${viewport.name}::${name}`);
    };

    await collectState("start");
    for (const section of sections) {
      await scrollToSection(page, section);
      await collectState(section);
    }

    await scrollToTop(page);
    await page.getByRole("button", { name: "Открыть меню" }).click();
    await page.locator('#site-menu[aria-hidden="false"]').waitFor();
    await collectState("menu-open");
    await page.keyboard.press("Escape");
    await page.locator('#site-menu[aria-hidden="true"]').waitFor({ state: "attached" });

    await scrollToSection(page, "international");
    await page.getByRole("group", { name: "Выбор города" }).getByRole("button", { name: /Токио/ }).click();
    await page.getByRole("heading", { name: "Токио", exact: true }).waitFor();
    await collectState("city-tokyo");

    await page.evaluate(() => document.querySelectorAll("details").forEach((details) => { details.open = true; }));
    await scrollToTop(page);
    await collectState("details-open");
    await page.close();
  }
} finally {
  await browser.close();
}

const selectors = [...results].map(([selector, states]) => ({ selector, states }))
  .sort((left, right) => left.states.length - right.states.length || left.selector.localeCompare(right.selector));
const unmatchedSelectors = selectors.filter(({ states }) => states.length === 0).length;
const report = { baseUrl, capturedAt: new Date().toISOString(), selectorCount: selectors.length, unmatchedSelectors, selectors };
await mkdir(reportDir, { recursive: true });
await writeFile(reportPath, JSON.stringify(report, null, 2), "utf8");
console.log(`${unmatchedSelectors} of ${selectors.length} selectors did not match in the sampled DOM states. See ${reportPath}`);
