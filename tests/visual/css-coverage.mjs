import { readdirSync, statSync, readFileSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { chromium } from '@playwright/test';

// CSS coverage: which selectors in the built production CSS actually match DOM
// in every state (4 viewports, all sections, menu, city, details open).
// Usage: node tests/visual/css-coverage.mjs
// Output: tests/visual/css-coverage.json

const ROOT = process.cwd();
const OUT = resolve(ROOT, 'tests', 'visual', 'css-coverage.json');
const BASE_URL = process.env.BASE_URL || 'http://localhost:4173/';
const CHROME_CHANNEL = process.env.CHROME_CHANNEL || 'chrome';
const log = (m) => console.log(`[${new Date().toISOString().slice(11, 19)}] ${m}`);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const VIEWPORTS = [
  { width: 360, height: 800, name: '360x800' },
  { width: 768, height: 1024, name: '768x1024' },
  { width: 1024, height: 768, name: '1024x768' },
  { width: 1440, height: 900, name: '1440x900' },
];
const STATE_NAMES = ['01-start', '02-directions', '03-projects', '04-expertise', '05-recognition', '06-globe', '07-menu-open', '08-city-tokyo', '09-details-open'];

// ---- 1. Parse production CSS: extract every selector (including nested @media) ----
const walkCss = (cssText) => {
  const selectors = [];
  const stripComments = (s) => s.replace(/\/\*[\s\S]*?\*\//g, '');
  const parse = (text) => {
    let i = 0;
    while (i < text.length) {
      const open = text.indexOf('{', i);
      if (open === -1) break;
      const head = text.slice(i, open).trim();
      const close = findMatching(text, open);
      if (close === -1) break;
      const body = text.slice(open + 1, close);
      if (head.startsWith('@media') || head.startsWith('@supports') || head.startsWith('@layer')) {
        parse(body);
      } else if (!head.startsWith('@') && head) {
        head.split(',').forEach((sel) => selectors.push(sel.trim()));
      }
      i = close + 1;
    }
  };
  const findMatching = (text, start) => {
    let depth = 0;
    for (let j = start; j < text.length; j++) {
      if (text[j] === '{') depth += 1;
      else if (text[j] === '}') {
        depth -= 1;
        if (depth === 0) return j;
      }
    }
    return -1;
  };
  parse(stripComments(cssText));
  return [...new Set(selectors)];
};

const cssFiles = [];
const walkDir = (dir) => {
  for (const name of readdirSync(dir)) {
    const p = resolve(dir, name);
    if (statSync(p).isDirectory()) walkDir(p);
    else if (name.endsWith('.css')) cssFiles.push(p);
  }
};
walkDir(resolve(ROOT, 'out'));
let selectors = [];
for (const file of cssFiles) {
  selectors.push(...walkCss(readFileSync(file, 'utf8')));
}
selectors = [...new Set(selectors)];
log(`prod css files=${cssFiles.length} selectors=${selectors.length}`);

// ---- 2. Browser: gather class/id/data-attr presence in each state ----
const browser = await chromium.launch({ channel: CHROME_CHANNEL, headless: true, timeout: 20000, args: ['--no-sandbox'] });
const stateHits = new Map(); // selector -> Set(stateKey) matched via either exact or pseudo-stripped
const domClasses = new Set();
const domIds = new Set();
const domDataAttrs = new Set();

const collect = async (page, stateKey) => {
  const res = await page.evaluate((sels) => {
    // Remove pseudo-elements and state pseudo-classes so the remaining
    // selector can be probed with querySelectorAll. Order matters:
    // longer pseudo-classes must come first (focus-visible before focus).
    const strip = (s) => s
      .replace(/::[a-z-]+/g, '')
      .replace(/:(after|before|selection|placeholder|marker|backdrop|cue)\b/g, '')
      .replace(/:(focus-visible|focus-within|hover|active|visited|target|current|any-link|focus)\b/g, '')
      .trim();
    const hit = new Set();
    for (const sel of sels) {
      let ok = false;
      try { if (document.querySelectorAll(sel).length > 0) ok = true; } catch { }
      if (!ok) {
        const probed = strip(sel) || '*';
        try { if (document.querySelectorAll(probed).length > 0) ok = true; } catch { }
      }
      if (ok) hit.add(sel);
    }
    const classes = new Set();
    document.querySelectorAll('*').forEach((el) => {
      const c = el.getAttribute('class');
      if (c) c.split(/\s+/).forEach((n) => { if (n) classes.add(n); });
    });
    const ids = new Set();
    document.querySelectorAll('[id]').forEach((el) => ids.add(el.getAttribute('id')));
    const dataAttrs = new Set();
    document.querySelectorAll('*').forEach((el) => {
      for (const attr of el.getAttributeNames()) if (attr.startsWith('data-')) dataAttrs.add(attr);
    });
    return { matched: [...hit], classes: [...classes], ids: [...ids], dataAttrs: [...dataAttrs] };
  }, selectors);
  for (const sel of res.matched) {
    if (!stateHits.has(sel)) stateHits.set(sel, new Set());
    stateHits.get(sel).add(stateKey);
  }
  res.classes.forEach((c) => domClasses.add(c));
  res.ids.forEach((id) => domIds.add(id));
  res.dataAttrs.forEach((a) => domDataAttrs.add(a));
  return res;
};

const stateActions = {
  '01-start': (page) => page.evaluate(() => { window.scrollTo(0, 0); document.querySelectorAll('details').forEach((d) => { d.open = false; }); }),
  '02-directions': (page) => page.evaluate(() => document.getElementById('directions')?.scrollIntoView({ block: 'start' })),
  '03-projects': (page) => page.evaluate(() => document.getElementById('projects')?.scrollIntoView({ block: 'start' })),
  '04-expertise': (page) => page.evaluate(() => document.getElementById('expertise')?.scrollIntoView({ block: 'start' })),
  '05-recognition': (page) => page.evaluate(() => document.getElementById('recognition')?.scrollIntoView({ block: 'start' })),
  '06-globe': (page) => page.evaluate(() => document.getElementById('international')?.scrollIntoView({ block: 'start' })),
  '07-menu-open': async (page) => {
    await page.evaluate(() => { window.scrollTo(0, 0); });
    await sleep(200);
    await page.click('.menu-button', { timeout: 5000 }).catch(() => {});
  },
  '08-city-tokyo': async (page) => {
    await page.keyboard.press('Escape').catch(() => {});
    await sleep(400);
    await page.evaluate(() => document.getElementById('international')?.scrollIntoView({ block: 'start' }));
    await sleep(300);
    await page.click('[data-city="tokyo"]', { timeout: 5000 }).catch(() => {});
  },
  '09-details-open': (page) => page.evaluate(() => {
    document.querySelectorAll('details').forEach((d) => { d.open = true; });
    window.scrollTo(0, 0);
  }),
};

for (const vp of VIEWPORTS) {
  const page = await browser.newPage({ viewport: { width: vp.width, height: vp.height } });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto(BASE_URL, { timeout: 30000, waitUntil: 'domcontentloaded' });
  await sleep(2000);
  for (const name of STATE_NAMES) {
    await stateActions[name]?.(page).catch((e) => log(`${vp.name} ${name}: ${String(e).split('\n')[0]}`));
    await sleep(400);
    await collect(page, `${vp.name}::${name}`);
    log(`${vp.name} ${name}: done`);
  }
  try { await page.close(); } catch {}
}
await browser.close().catch(() => {});

const report = {
  baseUrl: BASE_URL,
  capturedAt: new Date().toISOString(),
  selectorCount: selectors.length,
  domClasses: [...domClasses].sort(),
  domIds: [...domIds].sort(),
  domDataAttrs: [...domDataAttrs].sort(),
  selectors: selectors.map((sel) => ({
    selector: sel,
    used: stateHits.has(sel),
    states: stateHits.has(sel) ? [...stateHits.get(sel)] : [],
  })).sort((a, b) => Number(a.used) - Number(b.used) || a.selector.localeCompare(b.selector)),
};
writeFileSync(OUT, JSON.stringify(report, null, 2), 'utf8');
const used = report.selectors.filter((s) => s.used).length;
const dead = report.selectors.filter((s) => !s.used).length;
log(`selectors=${report.selectorCount} used=${used} dead=${dead} report=${OUT}`);
process.exit(0);