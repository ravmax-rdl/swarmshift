import { expect, test } from "bun:test";
import { branchRequest, MAX_OVERRIDES, overrideMinute } from "../src/branch";
import { nearest } from "../src/floor/draw";
import { floorHeader } from "./fixtures";

const params = {
  orders_pct: 130,
  policy: { k_star: 3 },
  absent_pct: 10,
  scans_missing_pct: null,
  overrides: [{ t: "06:05", type: "send_vehicle", vehicle: "R1", to: "D2" }],
  orders_file: null,
  task_time_pct: null,
  staff_pct: null,
  models: null,
  model_files: null,
};
const give = { t: "06:10", type: "reassign", task: "T0001", worker: "W02" };

test("a branch repeats the run's settings and overrides, plus the new one", () => {
  const header = floorHeader({ run: { scenario: "peak", policy: "swarmshift", seed: 3 }, params });
  expect(branchRequest(header, give)).toEqual({
    scenario: "peak",
    policy: "swarmshift",
    seed: 3,
    orders_pct: 130,
    absent_pct: 10,
    scans_missing_pct: null,
    models: null,
    overrides: [params.overrides[0]!, give],
  });
});

test("a branch of a run with models repeats them", () => {
  const header = floorHeader({ params: { ...params, models: ["anomaly", "forecaster"] } });
  const req = branchRequest(header, give);
  expect("refused" in req ? null : req.models).toEqual(["anomaly", "forecaster"]);
});

test("a run without params or overrides branches with just the new override", () => {
  const header = floorHeader({ run: { scenario: "tiny", policy: "fifo", seed: 0 } });
  const req = branchRequest(header, give);
  expect("refused" in req ? req.refused : req.overrides).toEqual([give]);
});

test("runs the run server can't remake are refused with the reason", () => {
  const refused = (more: object) => {
    const req = branchRequest(floorHeader({ params: { ...params, ...more } }), give);
    return "refused" in req ? req.refused : null;
  };
  expect(refused({ orders_file: "orders.csv" })).toContain("imported");
  expect(refused({ task_time_pct: 80 })).toContain("task times or staffing");
  expect(refused({ staff_pct: 120 })).toContain("task times or staffing");
  const full = Array.from({ length: MAX_OVERRIDES }, () => give);
  expect(refused({ overrides: full })).toContain(`at most ${MAX_OVERRIDES}`);
});

test("the override's minute is the paused one if the task was in the WMS before it, else the next", () => {
  // Paused at 06:10:30; the task appeared at 06:09:00, or at 06:10:00 exactly, or at 06:10:20.
  expect(overrideMinute("06:00", 630_000, 540_000)).toEqual({ clock: "06:10", atMs: 600_000 });
  expect(overrideMinute("06:00", 630_000, 600_000)).toEqual({ clock: "06:11", atMs: 660_000 });
  expect(overrideMinute("06:00", 630_000, 620_000)).toEqual({ clock: "06:11", atMs: 660_000 });
  expect(overrideMinute("23:58", 180_000, -Infinity)).toEqual({ clock: "00:01", atMs: 180_000 });
});

test("a drop lands on the nearest thing within reach, or nothing", () => {
  const people = [
    { id: "W01", x: 0, y: 0 },
    { id: "W02", x: 10, y: 0 },
  ];
  expect(nearest(people, { x: 7, y: 1 }, 5)?.id).toBe("W02");
  expect(nearest(people, { x: 5, y: 20 }, 5)).toBeNull();
  expect(nearest([], { x: 0, y: 0 }, 5)).toBeNull();
});
