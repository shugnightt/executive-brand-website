import type { Route } from "@playwright/test";

type StagingRouteOptions = {
  isEnding?: () => boolean;
  onBlocked?: () => void;
};

function wasCancelledDuringTeardown(error: unknown, isEnding: () => boolean): boolean {
  if (!isEnding() || !(error instanceof Error)) return false;
  const firstLine = error.message.split("\n", 1)[0].trim();
  return /^route\.(fetch|fulfill|abort): (Test ended\.|Target page, context or browser has been closed)$/.test(firstLine);
}

/** Forward public staging reads without allowing a redirect to escape the origin. */
export async function forwardStagingRequest(
  route: Route,
  origin: string,
  { isEnding = () => false, onBlocked = () => {} }: StagingRouteOptions = {},
): Promise<boolean> {
  const abortBlocked = async () => {
    // Record the denial before awaiting a browser that may already be closing.
    onBlocked();
    try {
      await route.abort();
    } catch (error) {
      if (!wasCancelledDuringTeardown(error, isEnding)) throw error;
    }
    return false;
  };
  const request = route.request();
  if (
    new URL(request.url()).origin !== origin ||
    !["GET", "HEAD"].includes(request.method()) ||
    request.redirectedFrom() !== null
  ) {
    return abortBlocked();
  }

  // route.continue() alone would let the browser follow redirects without
  // invoking the route handler again. Fetch one response and reject 3xx first.
  let response;
  try {
    response = await route.fetch({ maxRedirects: 0 });
  } catch (error) {
    if (wasCancelledDuringTeardown(error, isEnding)) return true;
    throw error;
  }
  if (response.status() >= 300 && response.status() < 400) {
    return abortBlocked();
  }
  try {
    await route.fulfill({ response });
  } catch (error) {
    if (!wasCancelledDuringTeardown(error, isEnding)) throw error;
  }
  return true;
}
