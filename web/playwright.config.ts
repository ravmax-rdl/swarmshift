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
    // A throwaway copy of the golden runs (the run form writes new logs into the runs folder),
    // a small grid over the tiny scenarios for the KPI board's summary.json, and a tiny-full
    // Swarmshift run with the committed anomaly detector for the anomaly panel.
    command:
      "rm -rf e2e-runs && mkdir e2e-runs && cp ../tests/golden/*.json.gz e2e-runs/ && " +
      "uv run --project .. swarmshift run --scenario ../data/scenarios/tiny-full.yaml --policy swarmshift " +
      "--models anomaly --models-dir ../models -o e2e-runs/tiny-full-swarmshift-0-ka.json.gz > /dev/null && " +
      "uv run --project .. swarmshift grid --runs e2e-runs --scenarios ../data/scenarios " +
      "--scenario tiny --scenario tiny-full --seeds 0-1 --workers 2 > /dev/null && " +
      "uv run --project .. swarmshift serve --runs e2e-runs --scenarios ../data/scenarios --static dist --port 8765",
    url: "http://127.0.0.1:8765/api/health",
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
  },
});
