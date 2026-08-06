import { mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const scriptDirectory = path.dirname(fileURLToPath(import.meta.url));
const projectRoot = path.resolve(scriptDirectory, "..");
const sourcePath = path.join(
  projectRoot,
  "assets",
  "globe",
  "source",
  "ne_110m_land.geojson",
);
const outputDirectory = path.join(projectRoot, "public", "globe");
const outputPath = path.join(outputDirectory, "world-light.svg");
const width = 2048;
const height = 1024;

const source = JSON.parse(await readFile(sourcePath, "utf8"));

function unwrapRing(ring) {
  let longitudeOffset = 0;
  let previousLongitude = ring[0][0];

  return ring.map(([longitude, latitude], index) => {
    if (index > 0) {
      const delta = longitude - previousLongitude;
      if (delta > 180) longitudeOffset -= 360;
      if (delta < -180) longitudeOffset += 360;
    }
    previousLongitude = longitude;
    return [longitude + longitudeOffset, latitude];
  });
}

function ringPath(ring, shift) {
  return unwrapRing(ring)
    .map(([longitude, latitude], index) => {
      const x = ((longitude + 180) / 360) * width + shift;
      const y = ((90 - latitude) / 180) * height;
      return `${index === 0 ? "M" : "L"}${x.toFixed(1)} ${y.toFixed(1)}`;
    })
    .join(" ") + " Z";
}

const polygons = [];
for (const feature of source.features) {
  const geometry = feature.geometry;
  if (!geometry) continue;
  if (geometry.type === "Polygon") polygons.push(geometry.coordinates);
  if (geometry.type === "MultiPolygon") polygons.push(...geometry.coordinates);
}

const landPaths = [-width, 0, width]
  .flatMap((shift) =>
    polygons.map((polygon) => polygon.map((ring) => ringPath(ring, shift)).join(" ")),
  )
  .map((pathData) => `<path d="${pathData}" />`)
  .join("\n    ");

const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">
  <metadata>
    Natural Earth 1:110m land data, public domain. Branded equirectangular render for this project.
  </metadata>
  <defs>
    <linearGradient id="ocean" x1="0" y1="0" x2="0.82" y2="1">
      <stop offset="0" stop-color="#d4d4ce" />
      <stop offset="0.52" stop-color="#b8bbb4" />
      <stop offset="1" stop-color="#979c95" />
    </linearGradient>
    <linearGradient id="land" x1="0.15" y1="0" x2="0.88" y2="1">
      <stop offset="0" stop-color="#777b75" />
      <stop offset="0.6" stop-color="#5d615c" />
      <stop offset="1" stop-color="#484b48" />
    </linearGradient>
  </defs>
  <rect width="${width}" height="${height}" fill="url(#ocean)" />
  <g fill="url(#land)" fill-rule="evenodd" stroke="#3f423f" stroke-width="1.35" stroke-linejoin="round">
    ${landPaths}
  </g>
</svg>
`;

await mkdir(outputDirectory, { recursive: true });
await writeFile(outputPath, svg, "utf8");

console.log(`Generated ${path.relative(projectRoot, outputPath)}`);
