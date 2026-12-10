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

  it("ignores a Playwright cancellation only once test teardown has started", async () => {
    const cancellation = new Error("route.fetch: Test ended.\nCall log: request cancelled");
    const { route, typed } = fakeRoute(origin + "/asset.js");
    route.fetch.mockRejectedValue(cancellation);
    await expect(forwardStagingRequest(typed, origin, { isEnding: () => false })).rejects.toBe(cancellation);
    await expect(forwardStagingRequest(typed, origin, { isEnding: () => true })).resolves.toBe(true);
  });

  it("keeps genuine request errors visible even during teardown", async () => {
    for (const message of ["route.fetch: connect ECONNRESET", "route.fetch: Test ended unexpectedly"]) {
      const { route, typed } = fakeRoute(origin + "/asset.js");
      const failure = new Error(message);
      route.fetch.mockRejectedValue(failure);
      await expect(forwardStagingRequest(typed, origin, { isEnding: () => true })).rejects.toBe(failure);
    }
  });

  it("only ignores a cancelled response fulfillment when teardown has begun", async () => {
    const { route, typed } = fakeRoute(origin + "/asset.js");
    const cancellation = new Error("route.fulfill: Target page, context or browser has been closed");
    route.fulfill.mockRejectedValue(cancellation);
    await expect(forwardStagingRequest(typed, origin, { isEnding: () => false })).rejects.toBe(cancellation);
    await expect(forwardStagingRequest(typed, origin, { isEnding: () => true })).resolves.toBe(true);

    const protocolError = new Error("route.fulfill: protocol error");
    route.fulfill.mockRejectedValue(protocolError);
    await expect(forwardStagingRequest(typed, origin, { isEnding: () => true })).rejects.toBe(protocolError);
  });

  it("still records and blocks a foreign origin or redirect while teardown is starting", async () => {
    for (const [url, status] of [["https://olgabelkova.ru/", 200], [origin + "/", 302]] as const) {
      const { route, typed } = fakeRoute(url, "GET", status);
      const onBlocked = vi.fn();
      route.abort.mockRejectedValue(new Error("route.abort: Test ended."));
      await expect(forwardStagingRequest(typed, origin, { isEnding: () => true, onBlocked })).resolves.toBe(false);
      expect(onBlocked).toHaveBeenCalledOnce();
      if (url !== origin + "/") expect(route.fetch).not.toHaveBeenCalled();
      expect(route.fulfill).not.toHaveBeenCalled();
    }
  });

  it("records a delayed redirect that arrives after teardown begins", async () => {
    const { route, typed, response } = fakeRoute(origin + "/", "GET", 302);
    let finishFetch!: () => void;
    route.fetch.mockImplementation(() => new Promise((resolve) => { finishFetch = () => resolve(response); }));
    const onBlocked = vi.fn();
    let ending = false;
    const pending = forwardStagingRequest(typed, origin, { isEnding: () => ending, onBlocked });
    ending = true;
    finishFetch();
    await expect(pending).resolves.toBe(false);
    expect(onBlocked).toHaveBeenCalledOnce();
    expect(route.abort).toHaveBeenCalledOnce();
    expect(route.fulfill).not.toHaveBeenCalled();
  });

  it("records a foreign-origin denial before waiting for a slow abort", async () => {
    const { route, typed } = fakeRoute("https://olgabelkova.ru/");
    let finishAbort!: () => void;
    route.abort.mockImplementation(() => new Promise<void>((resolve) => { finishAbort = resolve; }));
    const onBlocked = vi.fn();
    const pending = forwardStagingRequest(typed, origin, { isEnding: () => true, onBlocked });
    expect(onBlocked).toHaveBeenCalledOnce();
    expect(route.fetch).not.toHaveBeenCalled();
    finishAbort();
    await expect(pending).resolves.toBe(false);
  });
});
