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

test("gate colours cover truck and backout", async () => {
  const { COLORS } = await import("../src/floor/draw");
  expect(COLORS.gate).toEqual({ open: 0x6be0a0, closed: 0xff5a4f, truck: 0xf5a623, backout: 0x8ab4ff });
  expect(Object.keys(COLORS.state).sort()).toEqual([
    "break",
    "down",
    "handling",
    "idle",
    "moving",
    "picking",
    "searching",
    "waiting",
  ]);
});

test("floor marks place docks, staging, parking, reserve and overflow", async () => {
  const { floorMarks } = await import("../src/floor/draw");
  const docks: LogLayout = {
    name: "d",
    bay_width_m: 2,
    aisles: [{ id: "A01", entry: "A01.f", exit: "A01.b", slots: ["A01.s00", "A01.s01"] }],
    overflow: ["A01.s01"],
    nodes: [
      { id: "A01.f", x: 0, y: 0, kind: "end" },
      { id: "A01.s00", x: 0, y: 1, kind: "slot" },
      { id: "A01.s01", x: 0, y: 3, kind: "slot" },
      { id: "A01.b", x: 0, y: 4, kind: "end" },
      { id: "D1", x: 0, y: -8, kind: "dock" },
      { id: "ST1", x: 0, y: -4, kind: "staging" },
      { id: "PK", x: 3, y: -4, kind: "parking" },
      { id: "RS01", x: 6, y: 1, kind: "reserve" },
    ],
  };
  const marks = floorMarks(docks);
  expect(marks.docks.map((m) => m.id)).toEqual(["D1"]);
  expect(marks.staging.map((m) => m.id)).toEqual(["ST1"]);
  expect(marks.parking.map((m) => m.id)).toEqual(["PK"]);
  expect(marks.reserve.map((m) => m.id)).toEqual(["RS01"]);
  expect(marks.overflow.map((m) => m.id)).toEqual(["A01.s01"]);
  expect(floorMarks(layout).docks).toEqual([]);
});
