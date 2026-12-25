import { defineConfig } from "@playwright/test";

// Runs against servers that are already up: web (Vite dev, for the dev simulate tool), API and worker.
export default defineConfig({
  testDir: "./tests",
  workers: 1,
  fullyParallel: false,
  retries: 0,
  timeout: 15 * 60_000,
  expect: { timeout: 20_000 },
  reporter: [["list"], ["html", { open: "never" }], ...(process.env.CI ? [["github"]] : [])],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:5173",
    channel: "msedge",
    timezoneId: "UTC",
    viewport: { width: 1280, height: 900 },
    actionTimeout: 20_000,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
});
