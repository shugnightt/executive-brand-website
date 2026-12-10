import type { Route } from "@playwright/test";

/** Forward public staging reads without allowing a redirect to escape the origin. */
export async function forwardStagingRequest(route: Route, origin: string): Promise<boolean> {
  const request = route.request();
  if (
    new URL(request.url()).origin !== origin ||
    !["GET", "HEAD"].includes(request.method()) ||
    request.redirectedFrom() !== null
  ) {
    await route.abort();
    return false;
  }

  // route.continue() alone would let the browser follow redirects without
  // invoking the route handler again. Fetch one response and reject 3xx first.
  const response = await route.fetch({ maxRedirects: 0 });
  if (response.status() >= 300 && response.status() < 400) {
    await route.abort();
    return false;
  }
  await route.fulfill({ response });
  return true;
}
