import type { Route } from "@playwright/test";
import { describe, expect, it, vi } from "vitest";
import { forwardStagingRequest } from "../e2e/staging-network";

const origin = "http://staging.olgabelkova.ru";

function fakeRoute(url: string, method = "GET", status = 200, redirected = false) {
  const response = { status: () => status };
  const route = {
    request: () => ({ url: () => url, method: () => method, redirectedFrom: () => redirected ? {} : null }),
    fetch: vi.fn().mockResolvedValue(response),
    abort: vi.fn().mockResolvedValue(undefined),
    fulfill: vi.fn().mockResolvedValue(undefined),
  };
  return { route, typed: route as unknown as Route, response };
}

describe("staging browser network isolation", () => {
  it("forwards public reads without following redirects", async () => {
    const { route, typed, response } = fakeRoute(origin + "/asset.js");
    expect(await forwardStagingRequest(typed, origin)).toBe(true);
    expect(route.fetch).toHaveBeenCalledWith({ maxRedirects: 0 });
    expect(route.fulfill).toHaveBeenCalledWith({ response });
    expect(route.abort).not.toHaveBeenCalled();
  });

  it("blocks production, other origins and non-public methods before a request", async () => {
    for (const [url, method] of [["http://olgabelkova.ru/", "GET"], [origin + "/", "POST"],
                                ["https://staging.olgabelkova.ru/", "GET"]]) {
      const { route, typed } = fakeRoute(url, method);
      expect(await forwardStagingRequest(typed, origin)).toBe(false);
      expect(route.fetch).not.toHaveBeenCalled();
      expect(route.abort).toHaveBeenCalledOnce();
    }
  });

  it("blocks redirects rather than letting the browser follow them", async () => {
    const { route, typed } = fakeRoute(origin + "/", "GET", 302);
    expect(await forwardStagingRequest(typed, origin)).toBe(false);
    expect(route.fetch).toHaveBeenCalledWith({ maxRedirects: 0 });
    expect(route.fulfill).not.toHaveBeenCalled();
    expect(route.abort).toHaveBeenCalledOnce();
  });
});
