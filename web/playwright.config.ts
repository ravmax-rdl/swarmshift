import { defineConfig, devices } from "@playwright/test";

// Runs on Playwright's own Chromium (`bunx playwright install chromium-headless-shell`).
// CHROME_PATH can point at another Chromium, but not Helium: under Playwright its built-in
// content blocker holds some requests (PixiJS's renderer chunk), so the floor never draws.
const executablePath = process.env.CHROME_PATH || undefined;

export default defineConfig({
  testDir: "e2e",
  outputDir: "test-results",
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: "http://127.0.0.1:8765",
    trace: "retain-on-failure",
    launchOptions: { executablePath, args: ["--enable-unsafe-swiftshader", "--use-angle=swiftshader"] },
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: "uv run --project .. swarmshift serve --runs ../tests/golden --static dist --port 8765",
    url: "http://127.0.0.1:8765/api/health",
    reuseExistingServer: !process.env.CI,
    timeout: 60_000,
  },
});
