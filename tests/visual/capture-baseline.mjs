import { chromium } from '@playwright/test';
import { mkdirSync, writeFileSync, existsSync } from 'node:fs';
import { resolve } from 'node:path';

// Baseline capture: 4 viewports x 8 states.
// MODE=webgl  -> system Chrome (WebGL-ready, SwiftShader)
// MODE=fallback -> doaid headless-shell with --disable-gpu (orthographic fallback)
const MODE = process.env.MODE || 'webgl';
const ROOT = process.cwd();
// CAPTURE_DIR='baseline' (default) writes the reference; any other value
// (e.g. 'current') writes a comparison snapshot that never touches the baseline.
const CAPTURE_DIR = process.env.CAPTURE_DIR || 'baseline';
const OUT_DIR = resolve(ROOT, 'tests', 'visual', CAPTURE_DIR, MODE);
const BASE_URL = process.env.BASE_URL || 'http://localhost:4173/';
// Optional: explicit executable path for the fallback mode (e.g. doaid headless-shell).
const HS = process.env.HS;
const CHROME_CHANNEL = process.env.CHROME_CHANNEL || 'chrome';

const VIEWPORTS = [
  { width: 360, height: 800, name: '360x800' },
  { width: 768, height: 1024, name: '768x1024' },
  { width: 1024, height: 768, name: '1024x768' },
  { width: 1440, height: 900, name: '1440x900' },
];

const log = (msg) => console.log(`[${new Date().toISOString().slice(11, 19)}] ${MODE} ${msg}`);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const watchdog = setTimeout(() => {
  writeFileSync(resolve(OUT_DIR, 'baseline-timeout.txt'), new Date().toISOString(), 'utf8');
  process.exit(2);
}, 10 * 60 * 1000);

mkdirSync(OUT_DIR, { recursive: true });

// fallback mode must disable WebGL entirely (recent headless-shell ships
// SwiftShader WebGL, which would otherwise render `ready` frames and defeat
// the no-WebGL regression reference). --disable-webgl+--disable-webgl2 force
// the orthographic fallback DOM so `data-render-state` settles on "fallback".
const fallbackArgs = ['--no-sandbox', '--disable-gpu', '--disable-webgl', '--disable-webgl2'];
const launchOptions = MODE === 'webgl'
  ? { channel: CHROME_CHANNEL, headless: true, timeout: 20000, args: ['--no-sandbox'] }
  : HS
    ? { executablePath: HS, headless: true, timeout: 20000, args: fallbackArgs }
    : { headless: true, timeout: 20000, args: fallbackArgs };
const browser = await chromium.launch(launchOptions);

const summary = { mode: MODE, baseUrl: BASE_URL, capturedAt: new Date().toISOString(), viewports: [] };

for (const vp of VIEWPORTS) {
  const dir = resolve(OUT_DIR, vp.name);
  mkdirSync(dir, { recursive: true });
  log(`${vp.name}: open page`);
  const page = await browser.newPage({ viewport: { width: vp.width, height: vp.height } });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto(BASE_URL, { timeout: 30000, waitUntil: 'domcontentloaded' });
  await sleep(2500);

  // wait for render state to settle (fallback or ready), max 8s
  try {
    await page.waitForFunction(
      () => {
        const states = Array.from(document.querySelectorAll('[data-render-state]')).map((e) => e.getAttribute('data-render-state'));
        return states.length === 2 && states.every((s) => s === 'ready' || s === 'fallback');
      },
      { timeout: 8000 },
    );
  } catch {
    // keep whatever state is present for the screenshot
  }

  const shot = async (name) => {
    const path = resolve(dir, `${name}.png`);
    await page.screenshot({ path });
    log(`${vp.name}: ${name} -> ${existsSync(path) ? 'ok' : 'FAIL'}`);
  };

  await page.evaluate(() => window.scrollTo(0, 0));
  await sleep(500);
  await shot('01-start');

  await page.evaluate(() => document.getElementById('directions')?.scrollIntoView({ block: 'start' }));
  await sleep(1200);
  await shot('02-directions');

  await page.evaluate(() => document.getElementById('projects')?.scrollIntoView({ block: 'start' }));
  await sleep(1200);
  await shot('03-projects');

  await page.evaluate(() => document.getElementById('expertise')?.scrollIntoView({ block: 'start' }));
  await sleep(1200);
  await shot('04-expertise');

  await page.evaluate(() => document.getElementById('recognition')?.scrollIntoView({ block: 'start' }));
  await sleep(1200);
  await shot('05-recognition');

  await page.evaluate(() => document.getElementById('international')?.scrollIntoView({ block: 'start' }));
  await sleep(1500);
  await shot('06-globe');

  await page.evaluate(() => window.scrollTo(0, 0));
  await sleep(400);
  await page.click('.menu-button').catch(() => log(`${vp.name}: menu button not found`));
  await sleep(900);
  await shot('07-menu-open');
  await page.keyboard.press('Escape').catch(() => {});
  await sleep(600);

  await page.evaluate(() => document.getElementById('international')?.scrollIntoView({ block: 'start' }));
  await sleep(800);
  await page.click('[data-city="tokyo"]').catch(() => log(`${vp.name}: tokyo marker not found`));
  await sleep(1800);
  await shot('08-city-tokyo');

  const metrics = await page.evaluate(() => {
    const renderStates = Array.from(document.querySelectorAll('[data-render-state]')).map((e) => e.getAttribute('data-render-state'));
    const resources = performance.getEntriesByType('resource').map((r) => ({
      name: r.name.split('/').slice(-2).join('/'),
      initiatorType: r.initiatorType,
      duration: Math.round(r.duration),
      transferSize: r.transferSize || 0,
    }));
    return {
      title: document.title,
      bodyTextLength: document.body.innerText.length,
      elements: document.querySelectorAll('*').length,
      canvases: document.querySelectorAll('canvas').length,
      renderStates,
      resourceCount: resources.length,
      totalTransferSize: resources.reduce((s, r) => s + (r.transferSize || 0), 0),
      resources,
    };
  });

  summary.viewports.push({ ...vp, metrics });
  log(`${vp.name}: done`);
  try { await page.close(); } catch {}
}

writeFileSync(resolve(OUT_DIR, 'summary.json'), JSON.stringify(summary, null, 2), 'utf8');
log('ALL_DONE');
clearTimeout(watchdog);
process.exit(0);