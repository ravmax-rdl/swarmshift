import { expect, test } from "bun:test";
import { fitLayout, flagSlots } from "../src/floor/draw";
import type { FlagEvent, LogLayout } from "../src/log/types";
import { flag } from "./fixtures";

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

// Four aisles 3 m apart and 20 m deep: much deeper than wide, like the peak floor.
const aisles = (n: number, pitch: number, depth: number): LogLayout => ({
  name: "a",
  bay_width_m: 2,
  overflow: null,
  aisles: Array.from({ length: n }, (_, i) => ({ id: `A0${i + 1}`, entry: `A0${i + 1}.f`, exit: `A0${i + 1}.b`, slots: [] })),
  nodes: Array.from({ length: n }, (_, i) => [
    { id: `A0${i + 1}.f`, x: i * pitch, y: 0, kind: "end" as const },
    { id: `A0${i + 1}.b`, x: i * pitch, y: depth, kind: "end" as const },
  ]).flat(),
});

test("fit stretches the floor across the map, up to twice its depth's scale", () => {
  const deep = aisles(4, 3, 20); // 9 m × 20 m
  const fit = fitLayout(deep, 400, 300, 20);
  expect(fit.scale).toBeCloseTo(260 / 20, 6); // markers keep the smaller scale
  const left = fit.toScreen({ x: 0, y: 0 });
  const right = fit.toScreen({ x: 9, y: 0 });
  // 360 / 9 = 40 px a metre would fill the width, but the stretch stops at 2 × 13.
  expect(right.x - left.x).toBeCloseTo(9 * 26, 6);
  expect((left.x + right.x) / 2).toBeCloseTo(200, 6);
  const front = fit.toScreen({ x: 0, y: 0 });
  const back = fit.toScreen({ x: 0, y: 20 });
  expect(front.y - back.y).toBeCloseTo(260, 6);

  const fills = fitLayout(aisles(4, 3, 20), 250, 300, 20); // 210 / 9 ≈ 23.3 stays under the cap
  expect(fills.toScreen({ x: 9, y: 0 }).x - fills.toScreen({ x: 0, y: 0 }).x).toBeCloseTo(210, 6);
});

test("aisles take Figma's proportions of their pitch: a lane a third, racks 22/72", async () => {
  const { aisleBox } = await import("../src/floor/draw");
  const fit = fitLayout(aisles(4, 3, 20), 400, 300, 20); // 26 px a metre across: 78 px a pitch
  expect(fit.pitch).toBeCloseTo(78, 6);
  const box = aisleBox(fit);
  expect(box.half * 2).toBeCloseTo(78 / 3, 6);
  expect(box.rack).toBeCloseTo((78 * 22) / 72, 6);
  // A floor with one aisle has no pitch, so its lane follows the scale as before.
  const one = fitLayout(aisles(1, 3, 20), 400, 300, 20);
  expect(one.pitch).toBeNull();
  expect(aisleBox(one).half).toBeCloseTo(Math.max(2, one.scale * 0.6), 6);
});

test("the reason card docks on the half of the floor away from the worker", async () => {
  const { farSide } = await import("../src/floor/draw");
  const floor = aisles(4, 3, 20); // x 0 to 9
  expect(farSide(floor, 1)).toBe("right");
  expect(farSide(floor, 8)).toBe("left");
  expect(farSide(floor, 4.5)).toBe("right");
});

test("every agent state has a look in both themes, from the design tokens", async () => {
  const { floorPalette } = await import("../src/floor/draw");
  const light = floorPalette("light");
  const dark = floorPalette("dark");
  expect(Object.keys(light.agent).sort()).toEqual([
    "blocked",
    "break",
    "down",
    "handling",
    "idle",
    "moving",
    "picking",
    "searching",
    "waiting",
  ]);
  expect(light.agent.moving.color).toBe(0x0a0a0a); // viz/agent inverts in dark
  expect(dark.agent.moving.color).toBe(0xfafafa);
  expect(light.agent.picking.color).toBe(0xff6b00);
  expect(light.agent.waiting).toEqual({ color: 0xff6b00, hollow: true });
  expect(light.agent.blocked).toEqual({ color: 0xd2272e, hollow: false });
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

test("congestion climbs the heat ramp to the cap and past it", async () => {
  const { congestion, heatStep } = await import("../src/floor/draw");
  expect([0, 1, 2, 3, 4, 7].map((n) => congestion(n, 3))).toEqual([0, 1, 2, 3, 4, 4]);
  expect([0, 1, 3, 4, 6].map((n) => congestion(n, 6))).toEqual([0, 1, 2, 2, 3]);
  expect([0, 0.05, 0.2, 0.4, 0.9].map(heatStep)).toEqual([0, 1, 2, 3, 4]);
});

test("waiting tasks are marked at their node, and pick lists as one count at the depot", async () => {
  const { markerPositions } = await import("../src/floor/draw");
  const { floorHeader } = await import("./fixtures");
  const task = (id: string, node: string | null, cls: "pick" | "replenish" = "replenish") => ({
    id,
    cls,
    node,
    dock: null,
    sku: null,
    lines: 1,
    due: null,
    created: 0,
    visible: 0,
    assigned: null,
    agent: null,
    ended: null,
  });
  const marks = markerPositions(
    [task("T1", "s11"), task("T2", "s11"), task("T3", "s22"), task("P1", null, "pick"), task("P2", null, "pick")],
    floorHeader().layout,
  );
  expect(marks.map((m) => [m.node, m.x, m.y, m.tasks.map((t) => t.id)])).toEqual([
    ["s11", 0, 2, ["T1", "T2"]],
    ["s22", 10, 4, ["T3"]],
    ["dp", 0, -4, ["P1", "P2"]],
  ]);
  expect(markerPositions([task("P1", null, "pick")], { ...floorHeader().layout, nodes: [] })).toEqual([]);
});

test("a flag outlines the slot of the face it names, once per slot", () => {
  const flags = [flag(0, "s11.L1"), flag(1, "s11.R1"), flag(2, "s21.L2")] as FlagEvent[];
  expect(flagSlots(flags)).toEqual(["s11", "s21"]);
});
