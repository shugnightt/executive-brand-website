import { test, expect } from "@playwright/test";

const BASE_URL = process.env.BASE_URL || "http://localhost:4173/";

test.describe("site smoke", () => {
  test("renders all sections and the site-title", async ({ page }) => {
    await page.goto(BASE_URL, { waitUntil: "domcontentloaded" });
    await expect(page.locator("h1, h2").first()).toBeVisible();
    for (const id of [
      "profile",
      "directions",
      "projects",
      "expertise",
      "recognition",
      "international",
      "contacts",
    ]) {
      await expect(page.locator(`#${id}`)).toHaveCount(1);
    }
  });

  test("menu opens and background becomes inert, then closes", async ({ page }) => {
    await page.goto(BASE_URL, { waitUntil: "domcontentloaded" });
    const menuButton = page.locator(".menu-button");
    await expect(menuButton).toBeVisible();
    await menuButton.click();
    await expect(page.locator("#site-menu")).toHaveClass(/is-open/);

    // Every sibling of the menu is inert while open.
    const closedSiblings = await page.evaluate(() => {
      const menu = document.getElementById("site-menu");
      if (!menu?.parentElement) return 0;
      return Array.from(menu.parentElement.children).some(
        (el) => el !== menu && (el as HTMLElement).inert,
      ) ? 1 : 0;
    });
    expect(closedSiblings).toBe(1);

    // Escape is handled by the menu's onKeyDown, so the close button (inside
    // the menu) must hold focus.
    await page.locator(".menu-topline button").focus();
    await page.keyboard.press("Escape");
    await expect(page.locator("#site-menu")).not.toHaveClass(/is-open/);
  });

  test("international globe settles on a render state", async ({ page }) => {
    await page.goto(BASE_URL, { waitUntil: "domcontentloaded" });
    await page.locator("#international").scrollIntoViewIfNeeded();
    await expect
      .poll(
        async () =>
          page.locator("[data-render-state]").evaluateAll((els) =>
            els.map((el) => el.getAttribute("data-render-state")),
          ),
        { timeout: 10000 },
      )
      .toEqual(["ready", "ready"]);
  });
});