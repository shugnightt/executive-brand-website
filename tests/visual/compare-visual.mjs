import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import pngjs from "pngjs";
import pixelmatch from "pixelmatch";
import { renderModes, shotNames, viewports } from "./scenarios.mjs";

const mode = process.argv[2] || "webgl";
if (!renderModes.includes(mode)) {
  console.error("Use node tests/visual/compare-visual.mjs [webgl|fallback].");
  process.exit(2);
}

const baselineDir = resolve("tests", "visual", "baseline", mode);
const currentDir = resolve("tests", "visual", "current", mode);
const reportDir = resolve("tests", "visual", "report", mode);
const { PNG } = pngjs;
const thresholdPercent = 0.1;

for (const directory of [baselineDir, currentDir]) {
  if (!existsSync(resolve(directory, "summary.json"))) {
    console.error(`Completed capture not found: ${directory}`);
    process.exit(2);
  }
}

const rows = [];
for (const { name: viewport } of viewports) {
  const reportViewport = resolve(reportDir, viewport);
  mkdirSync(reportViewport, { recursive: true });

  for (const name of shotNames) {
    const shot = `${name}.png`;
    const baselinePath = resolve(baselineDir, viewport, shot);
    const currentPath = resolve(currentDir, viewport, shot);
    const reportPath = resolve(reportViewport, shot);
    rmSync(reportPath, { force: true });

    if (!existsSync(baselinePath) || !existsSync(currentPath)) {
      const status = existsSync(baselinePath) ? "missing-current" : "missing-baseline";
      rows.push({ viewport, shot, status });
      continue;
    }

    const baseline = PNG.sync.read(readFileSync(baselinePath));
    const current = PNG.sync.read(readFileSync(currentPath));
    const { width, height } = baseline;
    if (width !== current.width || height !== current.height) {
      rows.push({
        viewport,
        shot,
        status: "size-mismatch",
        baselineSize: [width, height],
        currentSize: [current.width, current.height],
      });
      continue;
    }

    const diff = new PNG({ width, height });
    const mismatchedPixels = pixelmatch(baseline.data, current.data, diff.data, width, height, { threshold: 0.1 });
    const diffPercent = (mismatchedPixels / (width * height)) * 100;
    writeFileSync(reportPath, PNG.sync.write(diff));
    rows.push({
      viewport,
      shot,
      status: diffPercent > thresholdPercent ? "diff" : "match",
      diffPercent: Number(diffPercent.toFixed(4)),
    });
  }
}

const differingShots = rows.filter(({ status }) => status !== "match").length;
const summary = { mode, thresholdPercent, comparedAt: new Date().toISOString(), differingShots, rows };
writeFileSync(resolve(reportDir, "summary.json"), JSON.stringify(summary, null, 2), "utf8");
console.log(`${mode}: ${differingShots} of ${rows.length} screenshots differ or could not be compared. See ${reportDir}`);
process.exitCode = differingShots === 0 ? 0 : 1;
