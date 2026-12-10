import { execFileSync } from "node:child_process";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { basename, extname, join, resolve } from "node:path";

/**
 * Generate optional WebP renditions from approved originals.
 *
 * - Source photos live in assets/originals/. The current site uses unchanged
 *   copies of these originals from public/images/; generating WebP does not
 *   change those active references.
 * - Output goes to public/images/<stem>.webp (desktop) and, for hero and
 *   projects, public/images/<stem>-mobile.webp.
 * - Every rendition keeps the source aspect ratio (width-only scaling);
 *   crops are still done by CSS object-fit/object-position, so the visible
 *   frame does not change.
 *
 * Usage: node scripts/optimize-images.mjs
 */

const ROOT = process.cwd();
const SOURCE_DIR = resolve(ROOT, "assets", "originals");
const OUTPUT_DIR = resolve(ROOT, "public", "images");
const QUALITY = "80";
const METHOD = "6";

// stem -> { desktop: target width, mobile?: target width }
const PLAN = {
  "Profile": { desktop: 1920, mobile: 720 },
  "ai-simulator": { desktop: 960, mobile: 640 },
  "era-of-science-fiction": { desktop: 1448, mobile: 800 },
  "unity-of-generations": { desktop: 1448, mobile: 800 },
  "composers-for-children": { desktop: 1448, mobile: 800 },
  "ramonas-ex": { desktop: 1448, mobile: 800 },
  "Moscow": { desktop: 1600 },
  "tokyo": { desktop: 1280 },
  "belgrade": { desktop: 1280 },
  "podgorica": { desktop: 1200 },
  "sofia": { desktop: 1280 },
  "nicosia": { desktop: 1200 },
};

const report = [];

for (const source of readdirSync(SOURCE_DIR).filter((file) =>
  /\.(jpe?g|png)$/i.test(file),
)) {
  const stem = basename(source, extname(source));
  const input = join(SOURCE_DIR, source);
  const plan = PLAN[stem] ?? { desktop: readDimensions(input).width };
  const { width, height } = readDimensions(input);

  const desktopWidth = Math.min(plan.desktop, width);
  encodeWebp(input, join(OUTPUT_DIR, `${stem}.webp`), desktopWidth);
  report.push({
    file: `${stem}.webp`,
    sourceWidth: width,
    sourceHeight: height,
    targetWidth: desktopWidth,
    bytes: statSync(join(OUTPUT_DIR, `${stem}.webp`)).size,
  });

  if (plan.mobile) {
    const mobileWidth = Math.min(plan.mobile, width);
    if (mobileWidth < width) {
      encodeWebp(input, join(OUTPUT_DIR, `${stem}-mobile.webp`), mobileWidth);
      report.push({
        file: `${stem}-mobile.webp`,
        targetWidth: mobileWidth,
        bytes: statSync(join(OUTPUT_DIR, `${stem}-mobile.webp`)).size,
      });
    }
  }
}

console.log(JSON.stringify(report, null, 2));

function readDimensions(file) {
  const raw = readFileSync(file);
  if (raw[0] === 0x89 && raw[1] === 0x50 && raw[2] === 0x4e && raw[3] === 0x47) {
    return { width: raw.readUInt32BE(16), height: raw.readUInt32BE(20) };
  }
  const probe = execFileSync(
    "ffprobe",
    [
      "-v", "error",
      "-select_streams", "v:0",
      "-show_entries", "stream=width,height",
      "-of", "csv=p=0",
      file,
    ],
    { encoding: "utf8" },
  ).trim();
  const [width, height] = probe.split(",").map(Number);
  return { width, height };
}

function encodeWebp(input, output, targetWidth) {
  const { width, height } = readDimensions(input);
  const scale = targetWidth / width;
  const targetHeight = Math.max(1, Math.round(height * scale));
  execFileSync(
    "ffmpeg",
    [
      "-hide_banner", "-loglevel", "error", "-y",
      "-i", input,
      "-vf", `scale=${targetWidth}:${targetHeight}:flags=lanczos`,
      "-frames:v", "1",
      "-c:v", "libwebp",
      "-quality", QUALITY,
      "-method", METHOD,
      output,
    ],
    { stdio: "inherit" },
  );
}
