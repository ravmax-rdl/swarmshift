import { expect, test } from "@playwright/test";

test("runs a new scenario from the form and plays it", async ({ page }) => {
  await page.goto("/?run=tiny-fifo-0");
  const form = page.getByRole("form", { name: "New run" });
  await form.getByLabel("Scenario", { exact: true }).selectOption("tiny");
  await form.getByLabel("Seed").fill("7");
  await form.getByLabel("Orders (% of the scenario)").fill("130");
  await form.getByRole("button", { name: "Run" }).click();
  await expect(page).toHaveURL(/run=tiny-fifo-7-o130/, { timeout: 30_000 });
  await expect(page.getByTestId("run-label")).toHaveText("tiny · fifo · seed 7 · orders 130%");
  await expect(page.locator("canvas")).toBeVisible();
});

test("a refused run says why", async ({ page }) => {
  await page.goto("/?run=tiny-fifo-0");
  const form = page.getByRole("form", { name: "New run" });
  await form.getByLabel("Seed").fill("1000");
  await form.getByRole("button", { name: "Run" }).click();
  await expect(page.getByTestId("run-error")).toBeVisible();
  await expect(page).toHaveURL(/run=tiny-fifo-0$/);
});
