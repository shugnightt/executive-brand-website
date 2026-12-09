import { once } from "node:events";
import { createServer } from "node:http";
import { readFile, realpath } from "node:fs/promises";
import { extname, isAbsolute, relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";

const host = "127.0.0.1";
const root = fileURLToPath(new URL("../out", import.meta.url));
const mimeTypes = {
  ".css": "text/css; charset=utf-8",
  ".html": "text/html; charset=utf-8",
  ".ico": "image/x-icon",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".js": "text/javascript; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".png": "image/png",
  ".svg": "image/svg+xml",
  ".txt": "text/plain; charset=utf-8",
  ".webp": "image/webp",
  ".woff": "font/woff",
  ".woff2": "font/woff2",
  ".xml": "application/xml; charset=utf-8",
};

export async function startPreview(port = 4173) {
  if (!Number.isInteger(port) || port < 1 || port > 65535) {
    throw new Error("PORT must be an integer from 1 to 65535.");
  }

  let exportRoot;
  try {
    exportRoot = await realpath(root);
    await readFile(resolve(exportRoot, "index.html"));
  } catch {
    throw new Error("Static export not found. Run npm run build first.");
  }

  const notFound = await readFile(resolve(exportRoot, "404.html")).catch(() => null);
  const server = createServer(async (request, response) => {
    if (request.method !== "GET" && request.method !== "HEAD") {
      response.writeHead(405, { Allow: "GET, HEAD" }).end();
      return;
    }

    let pathname;
    try {
      pathname = decodeURIComponent(new URL(request.url, `http://${host}`).pathname);
    } catch {
      response.writeHead(400).end();
      return;
    }

    try {
      const requestPath = pathname.endsWith("/") ? `${pathname}index.html` : pathname;
      const file = await realpath(resolve(exportRoot, `.${requestPath}`));
      const fileWithinExport = relative(exportRoot, file);
      if (fileWithinExport === ".." || fileWithinExport.startsWith(`..${sep}`) || isAbsolute(fileWithinExport)) {
        response.writeHead(404).end();
        return;
      }

      const content = await readFile(file);
      response.writeHead(200, {
        "Content-Length": content.length,
        "Content-Type": mimeTypes[extname(file)] ?? "application/octet-stream",
        "X-Content-Type-Options": "nosniff",
      }).end(request.method === "HEAD" ? undefined : content);
    } catch {
      response.writeHead(404, { "Content-Type": notFound ? mimeTypes[".html"] : mimeTypes[".txt"] });
      response.end(request.method === "HEAD" ? undefined : (notFound ?? "Not found"));
    }
  });

  server.listen(port, host);
  await once(server, "listening");
  return server;
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const port = Number(process.env.PORT ?? 4173);
  startPreview(port)
    .then(() => console.log(`Static export listening at http://${host}:${port}/`))
    .catch((error) => {
      console.error(error.message);
      process.exitCode = 1;
    });
}
