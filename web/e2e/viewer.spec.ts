import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";

test("the KPI board shows the grid's figures against FIFO, labelled as simulated", async ({ page }) => {
  await page.goto("/?view=board");
  await expect(page.getByTestId("board-label")).toContainText("In simulation, synthetic data");
  await page.getByRole("radio", { name: "tiny-full", exact: true }).click();
  const swarmshift = page.getByTestId("board-row-swarmshift");
  await expect(swarmshift).toContainText("Swarmshift");
  await expect(swarmshift).toContainText("/2"); // seeds better than FIFO, of 2
  await expect(page.getByRole("img", { name: /by policy, one dot per seed/ })).toBeVisible();
  await page.screenshot({ path: "test-results/board.png", fullPage: true });
});

test("two runs play side by side on one clock", async ({ page }) => {
  await page.goto("/?run=tiny-fifo-0&vs=tiny-swarmshift-0&t=600000");
  await expect(page.getByTestId("pane-policy")).toHaveText(["FIFO", "Swarmshift"]);
  await expect(page.getByTestId("run-label")).toHaveText(["tiny · seed 0", "tiny · seed 0"]);
  await expect(page.getByTestId("clock")).toHaveText("06:10:00");
  await expect(page.locator("canvas")).toHaveCount(2);
});

test("the reason card shows a worker's thresholds from the logged scores", async ({ page }) => {
  await page.goto("/?run=tiny-full-swarmshift-0&t=1500000");
  await page.getByTestId("dispatcher").locator("button[data-testid^=dispatch-]").first().click();
  const card = page.getByTestId("reason-card");
  await expect(card.getByTestId("reason-task")).toContainText("→");
  await expect(card.getByTestId("reason-text")).toContainText("P ");
  await expect(card.locator("[data-testid^=reason-class-]").first()).toBeVisible();
});

test("a branch from a paused moment plays beside its base with the override", async ({ page }) => {
  await page.goto("/?run=tiny-full-fifo-0&t=1200000");
  await page.getByRole("tab", { name: "Branch" }).click();
  const branch = page.getByTestId("branch");
  const task = branch.getByLabel("Task to give");
  const first = await task.locator("option").nth(1).getAttribute("value");
  await task.selectOption(first!);
  await branch.getByLabel("Worker to give it to").selectOption("W02");
  await expect(branch.getByTestId("branch-proposal")).toContainText(`give ${first} to W02`);
  await branch.getByRole("button", { name: "Simulate the rest of the shift" }).click();
  await expect(page).toHaveURL(/run=tiny-full-fifo-0&vs=tiny-full-fifo-0-x[0-9a-f]{8}&t=\d+/, { timeout: 30_000 });
  await expect(page.getByTestId("run-label").nth(1)).toHaveText("tiny-full · seed 0 · 1 override");
  await expect(page.getByTestId("override")).toContainText(`give ${first} to W02`);
});

test("a branch the server refuses says why and keeps the run playing", async ({ page }) => {
  await page.goto("/?run=tiny-full-fifo-0&t=1200000");
  await page.getByRole("tab", { name: "Branch" }).click();
  const branch = page.getByTestId("branch");
  await page.route("**/api/runs", (route) =>
    route.request().method() === "POST"
      ? route.fulfill({ status: 422, contentType: "application/json", body: '{"detail": "no task T9999"}' })
      : route.continue(),
  );
  const task = branch.getByLabel("Task to give");
  await task.selectOption((await task.locator("option").nth(1).getAttribute("value"))!);
  await branch.getByLabel("Worker to give it to").selectOption("W02");
  await branch.getByRole("button", { name: "Simulate the rest of the shift" }).click();
  await expect(branch.getByTestId("branch-error")).toHaveText("no task T9999");
  await expect(page).toHaveURL(/run=tiny-full-fifo-0&t=1200000$/);
  await page.getByRole("button", { name: "Play" }).click();
  await expect(page.getByTestId("clock")).not.toHaveText("06:20:00");
});

test("director mode plays a scene, and names the runs a scene needs", async ({ page }) => {
  await page.goto("/?scene=6");
  await expect(page.getByTestId("scene-title")).toContainText("Scene 6");
  await expect(page.getByTestId("board-label")).toBeVisible();
  await page.goto("/?scene=4");
  await expect(page.getByTestId("director-note")).toContainText("faults-swarmshift-0");
  await expect(page.getByTestId("director-note")).toContainText("swarmshift run --scenario faults --policy swarmshift");
  await page.goto("/?scene=99");
  await expect(page.getByTestId("director-note")).toContainText("There is no scene 99");
});

test("the anomaly panel lists the detector's flags, and the floor's legend names their outline", async ({ page }) => {
  await page.goto("/?run=tiny-full-swarmshift-0-ka&t=3000000");
  await expect(page.getByTestId("run-label")).toContainText("tiny-full · swarmshift · seed 0");
  await page.getByRole("tab", { name: "Models" }).click();
  const panel = page.getByTestId("anomaly-panel");
  await expect(panel.getByTestId("flag").first()).toContainText(/model \(0\.\d\d\)/);
  await expect(panel.getByTestId("flag").first()).toContainText("count CC");
  await expect(page.getByTestId("legend")).toContainText("Flagged scan's face");
  await expect(page.getByTestId("forecast-strip")).toHaveCount(0); // no forecaster in this run
});

test("scene 5 says why it isn't shown when no model is kept", async ({ page }) => {
  await page.goto("/?scene=5");
  await expect(page.getByTestId("director-note")).toContainText("keeps no model");
});

test("on a phone the panels are a sheet over the floor, with the dispatcher as the Queue tab", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/?run=tiny-full-swarmshift-0&t=1500000");
  await expect(page.locator("canvas")).toBeVisible();
  await expect(page.getByTestId("inspector")).toBeHidden();
  await page.getByRole("radio", { name: "Panels" }).click();
  await page.getByRole("tab", { name: "Queue" }).click();
  await page.getByTestId("dispatcher").locator("button[data-testid^=dispatch-]").first().click();
  await expect(page.getByTestId("inspector")).toBeHidden(); // back on the floor, the worker picked
  await expect(page.getByTestId("reason-card")).toBeVisible();
  await page.screenshot({ path: "test-results/phone.png" });
});

test("the flow card's rule labels clear the curve's points", async ({ page }) => {
  // The test server has no models; serve the committed manifest, which measured flow.
  const manifest = readFileSync(new URL("../../models/models.json", import.meta.url), "utf8");
  await page.route("**/api/models", (route) => route.fulfill({ contentType: "application/json", body: manifest }));
  await page.goto("/?view=board");
  const card = page.getByTestId("flow-card");
  await expect(card.locator("circle").first()).toBeVisible();
  const boxes = async (selector: string) => (await card.locator(selector).all()).map((el) => el.boundingBox());
  const labels = (
    await Promise.all(
      (await card.locator("text").all()).map(async (t) => ({ t: await t.textContent(), box: await t.boundingBox() })),
    )
  ).filter((l) => /peak|cap/.test(l.t ?? ""));
  expect(labels.length).toBeGreaterThan(0);
  const dots = await Promise.all(await boxes("circle"));
  for (const { t, box } of labels)
    for (const dot of dots) {
      const apart =
        box!.x + box!.width <= dot!.x ||
        dot!.x + dot!.width <= box!.x ||
        box!.y + box!.height <= dot!.y ||
        dot!.y + dot!.height <= box!.y;
      expect(apart, `"${t}" overlaps a point`).toBe(true);
    }
});
