import { readFileSync, readdirSync, existsSync, mkdirSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import pngjs from 'pngjs';
import pixelmatch from 'pixelmatch';

// Pixel comparison of current captures against the frozen baseline.
// Usage: node tests/visual/compare-visual.mjs [mode]
//   mode: webgl | fallback (default: webgl)
// result: tests/visual/report/<mode>.json + diff PNGs in tests/visual/report/<mode>/<viewport>/

const MODE = process.argv[2] || 'webgl';
const ROOT = process.cwd();
const BASELINE_DIR = resolve(ROOT, 'tests', 'visual', 'baseline', MODE);
const CURRENT_DIR = resolve(ROOT, 'tests', 'visual', 'current', MODE);
const REPORT_DIR = resolve(ROOT, 'tests', 'visual', 'report', MODE);
const PNGS = pngjs.PNG;
const THRESHOLD = 0.1; // percent of differing pixels accepted (deterministic anti-aliasing noise)

if (!existsSync(BASELINE_DIR)) {
  console.error(`Baseline dir not found: ${BASELINE_DIR}`);
  process.exit(2);
}
if (!existsSync(CURRENT_DIR)) {
  console.error(`Current captures not found: ${CURRENT_DIR}. Run capture-baseline.mjs with CAPTURE_DIR=current first.`);
  process.exit(2);
}

mkdirSync(REPORT_DIR, { recursive: true });

const viewports = readdirSync(BASELINE_DIR).filter((name) => existsSync(resolve(BASELINE_DIR, name, '01-start.png')));
const rows = [];

for (const viewport of viewports) {
  const baselineVp = resolve(BASELINE_DIR, viewport);
  const currentVp = resolve(CURRENT_DIR, viewport);
  const shots = readdirSync(baselineVp).filter((name) => name.endsWith('.png')).sort();
  const reportVp = resolve(REPORT_DIR, viewport);
  mkdirSync(reportVp, { recursive: true });

  let differs = 0;
  for (const shot of shots) {
    const aPath = resolve(baselineVp, shot);
    const bPath = resolve(currentVp, shot);
    if (!existsSync(bPath)) {
      rows.push({ viewport, shot, status: 'missing-current', diffPercent: 100 });
      differs += 1;
      continue;
    }
    const imgA = PNGS.sync.read(readFileSync(aPath));
    const imgB = PNGS.sync.read(readFileSync(bPath));
    const width = Math.min(imgA.width, imgB.width);
    const height = Math.min(imgA.height, imgB.height);
    if (imgA.width !== imgB.width || imgA.height !== imgB.height) {
      rows.push({ viewport, shot, status: 'size-mismatch', a: [imgA.width, imgA.height], b: [imgB.width, imgB.height] });
      differs += 1;
      continue;
    }
    const diff = new PNGS({ width, height });
    const mismatched = pixelmatch(imgA.data, imgB.data, diff.data, width, height, { threshold: 0.1 });
    const diffPercent = (mismatched / (width * height)) * 100;
    writeFileSync(resolve(reportVp, shot), PNGS.sync.write(diff));
    rows.push({ viewport, shot, status: diffPercent > THRESHOLD ? 'diff' : 'match', diffPercent: Number(diffPercent.toFixed(4)) });
    if (diffPercent > THRESHOLD) differs += 1;
  }
}

const summary = {
  mode: MODE,
  thresholdPercent: THRESHOLD,
  comparedAt: new Date().toISOString(),
  left: 'baseline',
  right: 'current',
  viewports,
  differingShots: rows.filter((r) => r.status === 'diff').length,
  rows,
};

writeFileSync(resolve(REPORT_DIR, 'summary.json'), JSON.stringify(summary, null, 2), 'utf8');
console.log(JSON.stringify({ differingShots: summary.differingShots, viewports: summary.viewports, rows }, null, 2));
process.exit(summary.differingShots === 0 ? 0 : 1);