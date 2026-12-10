import { test, expect } from "@playwright/test";
import { forwardStagingRequest } from "./staging-network";

let stagingGuard: { blocked: number; ending: boolean } | undefined;

test.beforeEach(async ({ context }) => {
  stagingGuard = undefined;
  const origin = process.env.STAGING_VERIFY_ORIGIN;
  if (!origin) return;
  if (!["https://staging.olgabelkova.ru", "http://staging.olgabelkova.ru"].includes(origin)) {
    throw new Error("Invalid staging browser origin");
  }
  const guard = { blocked: 0, ending: false };
  stagingGuard = guard;
  context.on("close", () => { guard.ending = true; });
  await context.route("**/*", async (route) => {
    await forwardStagingRequest(route, origin, {
      isEnding: () => guard.ending,
      onBlocked: () => { guard.blocked += 1; },
    });
  });
  await context.routeWebSocket("**/*", async (socket) => {
    guard.blocked += 1;
    await socket.close();
  });
});

test.afterEach(async ({ context }) => {
  if (stagingGuard) {
    stagingGuard.ending = true;
    // Keep interception active until every page is closed, then wait for
    // any delayed redirect or denied request before checking the count.
    await Promise.all(context.pages().map((page) => page.close({ reason: "Test ended." })));
    if (context.pages().length) throw new Error("Staging pages remained open during network teardown");
    await context.unrouteAll({ behavior: "wait" });
    expect(stagingGuard.blocked, "staging verification cannot follow redirects or contact other origins").toBe(0);
  }
});

test.describe("site smoke", () => {
  test("renders all sections and the page heading", async ({ page }) => {
    await page.goto("./", { waitUntil: "domcontentloaded" });
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    for (const id of [
      "profile",
      "directions",
      "projects",
      "expertise",
      "recognition",
      "experience",
      "international",
      "contacts",
    ]) {
      await expect(page.locator(`#${id}`)).toHaveCount(1);
    }
  });

  test("menu opens and background becomes inert, then closes", async ({ page }) => {
    await page.goto("./", { waitUntil: "domcontentloaded" });
    const menuButton = page.getByRole("button", { name: "Открыть меню" });
    const menu = page.locator("#site-menu");
    const background = menu.locator("xpath=../*[not(@id='site-menu')]");
    const backgroundInert = () => background.evaluateAll((elements) =>
      elements.filter((element): element is HTMLElement => element instanceof HTMLElement)
        .map((element) => element.inert),
    );
    const before = await backgroundInert();
    expect(before.length).toBeGreaterThan(0);

    await expect(async () => {
      if (await menu.getAttribute("aria-hidden") !== "false") {
        await menuButton.click({ timeout: 1_000 });
      }
      await expect(menu).toHaveAttribute("aria-hidden", "false", { timeout: 500 });
    }).toPass({ timeout: 15_000, intervals: [250, 500, 1_000] });
    await expect.poll(backgroundInert).toEqual(before.map(() => true));
    await expect(menu.getByRole("button", { name: "Закрыть" })).toBeFocused();

    await page.keyboard.press("Escape");
    await expect(menu).toHaveAttribute("aria-hidden", "true");
    await expect.poll(backgroundInert).toEqual(before);
    await expect(menuButton).toBeFocused();
  });

  test("both scenes render as expected and the city chooser opens Tokyo", async ({ page }, testInfo) => {
    await page.goto("./", { waitUntil: "domcontentloaded" });
    const international = page.locator("#international");
    await international.scrollIntoViewIfNeeded();

    const expectedState = testInfo.project.name === "chromium-fallback" ? "fallback" : "ready";
    await expect
      .poll(
        async () =>
          page.locator("[data-render-state]").evaluateAll((els) =>
            els.map((el) => el.getAttribute("data-render-state")),
          ),
        { timeout: 10000 },
      )
      .toEqual([expectedState, expectedState]);

    await international.getByRole("group", { name: "Выбор города" })
      .getByRole("button", { name: /Токио/ }).click();
    await expect(international.getByRole("heading", { name: "Токио" })).toBeVisible();
  });
});
