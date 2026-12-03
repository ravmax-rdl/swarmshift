import { expect, test } from "@playwright/test";

test("replays the golden run", async ({ page }) => {
  await page.goto("/?run=tiny-fifo-0&t=600000");
  await expect(page.getByTestId("clock")).toHaveText("06:10:00");
  await expect(page.getByTestId("agent-count")).toHaveText("3 agents");
  await expect(page.locator("canvas")).toBeVisible();
  await page.screenshot({ path: "test-results/smoke.png" });
});

test("a bad run id shows an error instead of a blank floor", async ({ page }) => {
  await page.goto("/?log=/api/runs/nope");
  await expect(page.getByTestId("error")).toContainText("Could not load");
});
