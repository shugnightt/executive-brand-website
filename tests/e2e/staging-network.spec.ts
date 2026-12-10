import { createServer } from "node:http";
import { test, expect } from "@playwright/test";
import { forwardStagingRequest } from "./staging-network";

test("closing a context safely cancels an outstanding allowed request", async ({ browser }) => {
  let markReceived!: () => void;
  const received = new Promise<void>((resolve) => { markReceived = resolve; });
  const server = createServer((_request, response) => {
    markReceived();
    // Keep the response pending until the context is closed.
    response.on("close", () => response.destroy());
  });
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  const address = server.address();
  if (!address || typeof address === "string") throw new Error("Local test server did not start");
  const origin = `http://127.0.0.1:${address.port}`;
  const context = await browser.newContext();
  let ending = false;
  let blocked = 0;
  let resolveRoute!: (value: boolean) => void;
  let rejectRoute!: (error: unknown) => void;
  const routeResult = new Promise<boolean>((resolve, reject) => { resolveRoute = resolve; rejectRoute = reject; });

  try {
    await context.route("**/*", async (route) => {
      try {
        resolveRoute(await forwardStagingRequest(route, origin, {
          isEnding: () => ending,
          onBlocked: () => { blocked += 1; },
        }));
      } catch (error) {
        rejectRoute(error);
      }
    });
    const page = await context.newPage();
    const navigation = page.goto(origin + "/").catch(() => undefined);
    await received;
    ending = true;
    await context.close({ reason: "Test ended." });
    await navigation;
    await expect(routeResult).resolves.toBe(true);
    expect(blocked).toBe(0);
  } finally {
    await context.close();
    server.closeAllConnections();
    await new Promise<void>((resolve) => server.close(() => resolve()));
  }
});

test("teardown waits for a delayed redirect denial", async ({ browser }) => {
  let markReceived!: () => void;
  let releaseRedirect!: () => void;
  let markAbortStarted!: () => void;
  let releaseAbort!: () => void;
  const received = new Promise<void>((resolve) => { markReceived = resolve; });
  const redirectReady = new Promise<void>((resolve) => { releaseRedirect = resolve; });
  const abortStarted = new Promise<void>((resolve) => { markAbortStarted = resolve; });
  const abortReady = new Promise<void>((resolve) => { releaseAbort = resolve; });
  let escapedRequests = 0;
  const server = createServer((request, response) => {
    if (request.url === "/escaped") {
      escapedRequests += 1;
      response.end();
      return;
    }
    markReceived();
    void redirectReady.then(() => response.writeHead(302, { Location: "/escaped" }).end());
  });
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  const address = server.address();
  if (!address || typeof address === "string") throw new Error("Local test server did not start");
  const origin = `http://127.0.0.1:${address.port}`;
  const context = await browser.newContext();
  let ending = false;
  let blocked = 0;
  let resolveRoute!: (value: boolean) => void;
  let rejectRoute!: (error: unknown) => void;
  const routeResult = new Promise<boolean>((resolve, reject) => { resolveRoute = resolve; rejectRoute = reject; });

  try {
    await context.route("**/*", async (route) => {
      const delayedRoute = new Proxy(route, {
        get(target, key, receiver) {
          if (key === "abort") return async () => {
            markAbortStarted();
            await abortReady;
            return target.abort();
          };
          const value = Reflect.get(target, key, receiver);
          return typeof value === "function" ? value.bind(target) : value;
        },
      });
      try {
        resolveRoute(await forwardStagingRequest(delayedRoute, origin, {
          isEnding: () => ending,
          onBlocked: () => { blocked += 1; },
        }));
      } catch (error) {
        rejectRoute(error);
      }
    });
    const page = await context.newPage();
    const navigation = page.goto(origin + "/").catch(() => undefined);
    await received;
    ending = true;
    releaseRedirect();
    await abortStarted;
    const teardown = (async () => {
      await page.close({ reason: "Test ended." });
      await context.unrouteAll({ behavior: "wait" });
    })();
    releaseAbort();
    await teardown;
    await navigation;
    await expect(routeResult).resolves.toBe(false);
    expect(blocked).toBe(1);
    expect(escapedRequests).toBe(0);
  } finally {
    releaseRedirect();
    releaseAbort();
    await context.close();
    server.closeAllConnections();
    await new Promise<void>((resolve) => server.close(() => resolve()));
  }
});
