import { expect, test } from "bun:test";
import { buildFloorState, DEFAULT_K_STAR, occupancyLevel } from "../src/replay/floorstate";
import { buildTimeline } from "../src/replay/timeline";
import { assign, created, type Event, flag, floorLog, forecast, kpi, move } from "./fixtures";

const stateOf = (events: Event[], header = {}) => {
  const log = floorLog(events, header);
  return buildFloorState(log, buildTimeline(log));
};

test("the last node an agent reached, along a leg and after it", () => {
  const log = floorLog([move("W01", 1_000, 5_000, ["dp", "e1", "s11", "s12"])]);
  const tl = buildTimeline(log);
  expect(tl.nodeAt("W01", 0)).toBe("dp");
  expect(tl.nodeAt("W01", 2_000)).toBe("dp");
  expect(tl.nodeAt("W01", 4_000)).toBe("s11");
  expect(tl.nodeAt("W01", 9_000)).toBe("s12");
});

test("occupancy counts people on foot at an aisle's slots, not riders or people at its ends", () => {
  const fs = stateOf([
    move("W01", 0, 1_000, ["dp", "e1", "s11"]),
    move("W02", 0, 1_000, ["dp", "e1", "s11", "s12"]),
    move("W03", 0, 1_000, ["dp", "e1", "s11"]),
    { type: "vehicle", t: 0, vehicle: "R1", state: "taken", driver: "W03" },
    move("R1", 0, 1_000, ["dp", "e1", "s11"]),
    move("W01", 2_000, 3_000, ["s11", "e1"]),
  ]);
  expect(Object.fromEntries(fs.occupancy(1_500))).toEqual({ A1: 2, A2: 0 });
  expect(Object.fromEntries(fs.occupancy(3_500))).toEqual({ A1: 1, A2: 0 });
});

test("occupancy is measured against the cap", () => {
  expect([0, 2, 3, 4].map((n) => occupancyLevel(n, 3))).toEqual(["empty", "below", "at", "above"]);
});

test("the cap is the run's k_star, or Swarmshift's default for runs without one", () => {
  expect(stateOf([]).kStar).toBe(DEFAULT_K_STAR);
  const params = {
    orders_pct: 100,
    policy: { k_star: 4 },
    absent_pct: null,
    scans_missing_pct: null,
    overrides: null,
    orders_file: null,
    task_time_pct: null,
    staff_pct: null,
  };
  expect(stateOf([], { params }).kStar).toBe(4);
});

test("a task waits from creation until it is assigned, cancelled or done", () => {
  const fs = stateOf([
    created("T1", 1_000),
    created("T2", 1_000),
    created("T3", 1_000),
    assign("T1", "W01", 5_000),
    { type: "task_cancelled", t: 6_000, task: "T2", reason: "no free space" },
  ]);
  const ids = (t: number) => fs.waitingTasks(t).map((task) => task.id);
  expect(ids(500)).toEqual([]);
  expect(ids(1_000)).toEqual(["T1", "T2", "T3"]);
  expect(ids(5_000)).toEqual(["T2", "T3"]);
  expect(ids(6_000)).toEqual(["T3"]);
});

test("a task is in the WMS from its visible event, or from creation in logs without them", () => {
  const seen = stateOf([created("T1", 1_000), { type: "task_visible", t: 4_000, task: "T1" }]);
  expect(seen.tasks.get("T1")?.visible).toBe(4_000);
  const old = stateOf([created("T1", 1_000)], { schema_version: "1.3.0" });
  expect(old.tasks.get("T1")?.visible).toBe(1_000);
});

test("an outbound truck stands at its dock until it departs, then the next one until the shift ends", () => {
  const fs = stateOf([
    created("L1", 100, { cls: "load", node: "D1", dock: "D1", due: 2_000_000 }),
    created("L2", 100, { cls: "load", node: "D1", dock: "D1", due: 5_000_000 }),
    { type: "truck_depart", t: 2_000_000, dock: "D1", orders_on_time: 5, orders_late: 1 },
  ]);
  const at = (t: number) => fs.trucksAt(t).map((tr) => [tr.dock, tr.kind, tr.until, tr.departs]);
  expect(at(0)).toEqual([["D1", "outbound", 2_000_000, 2_000_000]]);
  expect(fs.trucksAt(0)[0]).toMatchObject({ onTime: 5, late: 1 });
  expect(at(2_000_000)).toEqual([["D1", "outbound", 3_600_000, 5_000_000]]);
});

test("an inbound truck stays from its arrival until its unload tasks are done", () => {
  const unload = { cls: "unload" as const, node: "D2", dock: "D2" };
  const fs = stateOf([
    { type: "truck_arrive", t: 1_000, dock: "D2", pallets: 2 },
    created("U1", 1_000, unload),
    created("U2", 1_000, unload),
    { type: "task_done", t: 8_000, task: "U1", agent: "W03" },
    { type: "task_done", t: 9_000, task: "U2", agent: "W03" },
  ]);
  expect(fs.trucksAt(500)).toEqual([]);
  expect(fs.trucksAt(1_000).map((tr) => [tr.dock, tr.kind, tr.pallets])).toEqual([["D2", "inbound", 2]]);
  expect(fs.trucksAt(8_999)).toHaveLength(1);
  expect(fs.trucksAt(9_000)).toEqual([]);
});

test("an inbound truck not unloaded by the end of the shift stays to the end", () => {
  const fs = stateOf([
    { type: "truck_arrive", t: 1_000, dock: "D2", pallets: 1 },
    created("U1", 1_000, { cls: "unload", node: "D2", dock: "D2" }),
  ]);
  expect(fs.trucksAt(3_599_999)).toHaveLength(1);
});

test("the KPIs at a time are the last KPI event at or before it", () => {
  const fs = stateOf([kpi(60_000, { tasks_done: 1 }), kpi(120_000, { tasks_done: 4 })]);
  expect(fs.kpiAt(30_000)).toBeNull();
  expect(fs.kpiAt(60_000)?.tasks_done).toBe(1);
  expect(fs.kpiAt(119_999)?.tasks_done).toBe(1);
  expect(fs.kpiAt(500_000)?.tasks_done).toBe(4);
  expect(fs.kpiSeries).toHaveLength(2);
});

test("a person's assignment at a time is their last one", () => {
  const fs = stateOf([created("T1", 0), created("T2", 0), assign("T1", "W01", 1_000), assign("T2", "W01", 9_000)]);
  expect(fs.assignAt("W01", 500)).toBeNull();
  expect(fs.assignAt("W01", 5_000)?.task).toBe("T1");
  expect(fs.assignAt("W01", 9_000)?.task).toBe("T2");
  expect(fs.assignAt("W02", 9_000)).toBeNull();
});

test("overrides and placements are listed in time order, and placements show for a while", () => {
  const fs = stateOf([
    {
      type: "override",
      t: 600_000,
      spec: { t: "06:10", type: "reassign", task: "T1", worker: "W02" },
      applied: false,
      reason: "no task T1",
    },
    { type: "place", t: 100_000, task: "P1", sku: "SKU1", slots: ["s21"], rule: "larder", reason: "near its face" },
  ]);
  expect(fs.overrides.map((o) => o.applied)).toEqual([false]);
  expect(fs.placesAt(50_000)).toEqual([]);
  expect(fs.placesAt(100_000).map((p) => p.slots)).toEqual([["s21"]]);
  expect(fs.placesAt(100_000 + 5 * 60_000)).toEqual([]);
});

test("a log with none of these events gives empty answers", () => {
  const fs = stateOf([move("W01", 0, 1_000, ["dp", "e1"])], { schema_version: "1.2.0" });
  expect(fs.waitingTasks(500)).toEqual([]);
  expect(fs.trucksAt(500)).toEqual([]);
  expect(fs.kpiAt(500)).toBeNull();
  expect(fs.assignAt("W01", 500)).toBeNull();
  expect(fs.overrides).toEqual([]);
  expect(fs.placesAt(500)).toEqual([]);
  expect(Object.fromEntries(fs.occupancy(500))).toEqual({ A1: 0, A2: 0 });
});

test("flags so far, newest first, and the faces flagged in the last five minutes", () => {
  const fs = stateOf([flag(600_000, "s11.L1"), flag(900_000, "s21.R1", { sku: "SKU2" })]);
  expect(fs.flags.map((f) => f.t)).toEqual([600_000, 900_000]);
  expect(fs.flagsAt(599_999)).toEqual([]);
  expect(fs.flagsAt(900_000).map((f) => f.sku)).toEqual(["SKU2", "SKU1"]);
  expect(fs.flaggedAt(899_999).map((f) => f.location)).toEqual(["s11.L1"]);
  expect(fs.flaggedAt(1_000_000).map((f) => f.location)).toEqual(["s21.R1"]); // s11's 5 min are up
  expect(fs.flaggedAt(1_200_000)).toEqual([]);
});

test("the latest forecast at a time", () => {
  const fs = stateOf([forecast(0, 4, 5), forecast(300_000, 6, 2)]);
  expect(fs.forecasts.length).toBe(2);
  expect(fs.forecastAt(299_999)?.predicted.pick).toBe(4);
  expect(fs.forecastAt(300_000)?.predicted.pick).toBe(6);
});

test("a log from before 1.7.0 has no flags or forecasts", () => {
  const fs = stateOf([kpi(60_000)]);
  expect(fs.flags).toEqual([]);
  expect(fs.flagsAt(1e9)).toEqual([]);
  expect(fs.flaggedAt(1e9)).toEqual([]);
  expect(fs.forecasts).toEqual([]);
  expect(fs.forecastAt(1e9)).toBeNull();
});
