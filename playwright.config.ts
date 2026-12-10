import { defineConfig } from "@playwright/test";

const previewUrl = "http://127.0.0.1:4173/";

export default defineConfig({
  testDir: "./tests/e2e",
  timeout: 30000,
  fullyParallel: false,
  retries: 0,
  workers: 1,
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: process.env.BASE_URL || previewUrl,
    channel: process.env.CHROME_CHANNEL,
    trace: "retain-on-failure",
    headless: true,
    contextOptions: {
      reducedMotion: "reduce",
      ...(process.env.STAGING_VERIFY_ORIGIN ? { serviceWorkers: "block" as const } : {}),
    },
    viewport: { width: 1440, height: 900 },
  },
  projects: [
    {
      name: "chromium",
      use: { browserName: "chromium", launchOptions: { args: ["--enable-unsafe-swiftshader"] } },
    },
    {
      name: "chromium-fallback",
      use: { browserName: "chromium", launchOptions: { args: ["--disable-webgl", "--disable-webgl2"] } },
    },
  ],
});
