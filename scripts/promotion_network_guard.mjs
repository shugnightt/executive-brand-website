/** The production browser may perform only public reads on this HTTPS origin. */
export const PRODUCTION_ORIGIN = "https://olgabelkova.ru";

export function isAllowedProductionRequest(value, method, redirected) {
  try {
    const url = new URL(value);
    return url.origin === PRODUCTION_ORIGIN && !url.username && !url.password &&
      ["GET", "HEAD"].includes(method) && !redirected;
  } catch {
    return false;
  }
}
