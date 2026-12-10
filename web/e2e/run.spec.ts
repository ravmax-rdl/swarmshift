import { expect, test } from "@playwright/test";

test("runs a new scenario from the form and plays it", async ({ page }) => {
  await page.goto("/?run=tiny-fifo-0");
  await page.getByRole("button", { name: "Run simulation" }).click();
  const form = page.getByRole("form", { name: "New run" });
  await form.getByLabel("Scenario", { exact: true }).selectOption("tiny");
  await form.getByLabel("Seed").fill("7");
  await form.getByLabel("Orders (% of scenario)").fill("130");
  await form.getByRole("button", { name: "Run shift" }).click();
  await expect(page).toHaveURL(/run=tiny-fifo-7-o130/, { timeout: 30_000 });
  await expect(page.getByTestId("run-label")).toHaveText("tiny · fifo · seed 7 · orders 130%");
  await expect(page.locator("canvas")).toBeVisible();
});

test("a run with staff absent and scans missing says so", async ({ page }) => {
  await page.goto("/?run=tiny-fifo-0");
  await page.getByRole("button", { name: "Run simulation" }).click();
  const form = page.getByRole("form", { name: "New run" });
  await form.getByLabel("Staff absent (%)").fill("34");
  await form.getByLabel("Scans missing (%)").fill("20");
  await form.getByRole("button", { name: "Run shift" }).click();
  await expect(page).toHaveURL(/run=tiny-fifo-0-a34-m20/, { timeout: 30_000 });
  await expect(page.getByTestId("run-label")).toHaveText("tiny · fifo · seed 0 · 34% absent · 20% scans missing");
  await expect(page.getByTestId("agent-count")).toHaveText("2 agents · 1 absent");
});

test("a refused run says why", async ({ page }) => {
  await page.goto("/?run=tiny-fifo-0");
  await page.getByRole("button", { name: "Run simulation" }).click();
  const form = page.getByRole("form", { name: "New run" });
  await form.getByLabel("Seed").fill("1000");
  await form.getByRole("button", { name: "Run shift" }).click();
  await expect(page.getByTestId("run-error")).toBeVisible();
  await expect(page).toHaveURL(/run=tiny-fifo-0$/);
});
