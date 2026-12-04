import { expect, test } from "bun:test";
import { fitLayout } from "../src/floor/draw";
import type { LogLayout } from "../src/log/types";

const layout: LogLayout = {
  name: "t",
  bay_width_m: 2,
  aisles: [],
  overflow: null,
  nodes: [
    { id: "a", x: -3, y: -2, kind: "depot" },
    { id: "b", x: 6, y: 12, kind: "end" },
  ],
};

test("fit keeps the layout inside the canvas and puts the front at the bottom", () => {
  const fit = fitLayout(layout, 400, 300, 20);
  const a = fit.toScreen({ x: -3, y: -2 });
  const b = fit.toScreen({ x: 6, y: 12 });
  for (const p of [a, b]) {
    expect(p.x).toBeGreaterThanOrEqual(20);
    expect(p.x).toBeLessThanOrEqual(380);
    expect(p.y).toBeGreaterThanOrEqual(20);
    expect(p.y).toBeLessThanOrEqual(280);
  }
  expect(a.y).toBeGreaterThan(b.y);
  expect(fit.scale).toBeCloseTo(260 / 14, 6);
});
