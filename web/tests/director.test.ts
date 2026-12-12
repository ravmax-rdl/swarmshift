import { expect, test } from "bun:test";
import {
  aisleFocus,
  calloutAt,
  firstDown,
  firstFlag,
  firstGateClosed,
  firstOverCap,
  firstUnseenCatch,
  nextAssign,
} from "../src/director/anchors";
import { SCENES, sceneById, sceneRefusal } from "../src/director/scenes";
import { buildFloorState } from "../src/replay/floorstate";
import { buildTimeline } from "../src/replay/timeline";
import { assign, flag, floorHeader, floorLog, forecast, move } from "./fixtures";

const POLICIES = new Set(["fifo", "greedy", "hungarian", "swarmshift"]);

test("every scene's runs are seed 0 of a scenario that ships", async () => {
  for (const scene of SCENES) {
    if (scene.kind !== "replay") continue;
    for (const id of scene.runs) {
      const match = /^([a-z0-9-]+)-([a-z]+)-0$/.exec(id);
      expect(match, `${id} in scene ${scene.id}`).not.toBeNull();
      expect(POLICIES.has(match![2]!)).toBe(true);
      expect(await Bun.file(`../data/scenarios/${match![1]}.yaml`).exists()).toBe(true);
    }
  }
});

test("scenes are found by number, and unknown numbers aren't", () => {
  expect(sceneById(3)?.id).toBe(3);
  expect(sceneById(5)?.title).toContain("models");
  expect(sceneById(99)).toBeNull();
});

test("the first moment an aisle holds more people than the cap", () => {
  const log = floorLog([move("W01", 0, 1_000, ["dp", "e1", "s11"]), move("W02", 4_000, 5_000, ["dp", "e1", "s12"])]);
  const tl = buildTimeline(log);
  const fs = buildFloorState(log, tl);
  expect(firstOverCap(log, tl, { ...fs, kStar: 1 }, 1_000)).toEqual({ t: 5_000, aisle: "A1" });
  expect(firstOverCap(log, tl, fs, 1_000)).toBeNull();
});

test("the first gate to close, after a time", () => {
  const log = floorLog([
    { type: "gate", t: 2_000, aisle: "A1", state: "closed" },
    { type: "gate", t: 3_000, aisle: "A1", state: "open" },
    { type: "gate", t: 9_000, aisle: "A2", state: "closed" },
  ]);
  expect(firstGateClosed(log)).toEqual({ t: 2_000, aisle: "A1" });
  expect(firstGateClosed(log, 5_000)).toEqual({ t: 9_000, aisle: "A2" });
  expect(firstGateClosed(floorLog([]))).toBeNull();
});

test("the next assignment with threshold scores, preferring one that weighed two classes", () => {
  const one = { "P.pick": 0.9, "s.pick": 9, "theta.pick": 3 };
  const two = { ...one, "P.count": 0.2, "s.count": 1, "theta.count": 2 };
  const log = floorLog([
    assign("T1", "W01", 1_000, {}),
    assign("T2", "W02", 2_000, one),
    assign("T3", "W03", 3_000, two),
  ]);
  expect(nextAssign(log, 0)).toEqual({ t: 3_000, agent: "W03" });
  expect(nextAssign(floorLog([assign("T2", "W02", 2_000, one)]), 0)).toEqual({ t: 2_000, agent: "W02" });
  expect(nextAssign(log, 4_000)).toBeNull();
});

test("the first unseen picker the driver's check caught, and the first vehicle down", () => {
  const log = floorLog([
    { type: "safety_check", t: 1_000, aisle: "A1", truck: "R1", unseen: [], stale: null },
    { type: "safety_check", t: 2_000, aisle: "A2", truck: "R1", unseen: ["W02"], stale: null },
    { type: "vehicle", t: 5_000, vehicle: "R1", state: "down", driver: null },
  ]);
  expect(firstUnseenCatch(log)).toEqual({ t: 2_000, aisle: "A2", agent: "W02", vehicle: "R1" });
  expect(firstDown(log)).toEqual({ t: 5_000, vehicle: "R1" });
  expect(firstDown(floorLog([]))).toBeNull();
});

test("the camera frames an aisle with a margin", () => {
  expect(aisleFocus(floorHeader().layout, "A2", 2)).toEqual({ x0: 8, y0: -2, x1: 12, y1: 8 });
  expect(aisleFocus(floorHeader().layout, "nope", 2)).toBeNull();
});

test("a callout shows from its time until the next one's", () => {
  const callouts = [
    { from: -10_000, text: () => "before" },
    { from: 0, text: () => "at" },
  ];
  const shown = (t: number) => calloutAt(callouts, t, 50_000)?.text({ t: 0 }) ?? null;
  expect(shown(30_000)).toBeNull();
  expect(shown(40_000)).toBe("before");
  expect(shown(50_000)).toBe("at");
  expect(shown(90_000)).toBe("at");
});

test("a callout can be timed by its own moment, and is skipped without one", () => {
  const callouts = [
    { from: 0, text: () => "at" },
    { from: 0, at: (m: { flag?: { t: number } }) => m.flag?.t ?? null, text: () => "flag" },
  ];
  const shown = (t: number, moment: { t: number; flag?: { t: number } }) =>
    calloutAt(callouts, t, moment.t, moment)?.text(moment) ?? null;
  expect(shown(60_000, { t: 50_000, flag: { t: 70_000 } })).toBe("at");
  expect(shown(70_000, { t: 50_000, flag: { t: 70_000 } })).toBe("flag");
  expect(shown(90_000, { t: 50_000 })).toBe("at");
});

test("the first flag after a time", () => {
  const log = floorLog([flag(600_000, "s11.L1"), flag(900_000, "s21.R1", { sku: "SKU2" })]);
  expect(firstFlag(log)).toMatchObject({ t: 600_000, sku: "SKU1", location: "s11.L1" });
  expect(firstFlag(log, 600_001)).toMatchObject({ t: 900_000, sku: "SKU2" });
  expect(firstFlag(log, 900_001)).toBeNull();
});

test("scene 3 names the cap its run used", () => {
  const scene = sceneById(3)!;
  if (scene.kind !== "replay") throw new Error("scene 3 is a replay");
  const params = {
    orders_pct: 100,
    policy: { k_star: 4 },
    absent_pct: null,
    scans_missing_pct: null,
    overrides: null,
    orders_file: null,
    task_time_pct: null,
    staff_pct: null,
    models: null,
    model_files: null,
  };
  const log = floorLog([{ type: "gate", t: 60_000, aisle: "A1", state: "closed" }], { params });
  const timeline = buildTimeline(log);
  const moment = scene.moment(log, timeline, buildFloorState(log, timeline))!;
  expect(moment).toEqual({ t: 60_000, aisle: "A1", kStar: 4 });
  expect(scene.callouts[0]!.text(moment)).toBe("Swarmshift caps each aisle at 4 pickers checked in.");
});

test("scene 4 calls out the first flag after it starts", () => {
  const scene = sceneById(4)!;
  if (scene.kind !== "replay") throw new Error("scene 4 is a replay");
  const log = floorLog([
    flag(100_000, "s11.L1"),
    { type: "vehicle", t: 600_000, vehicle: "R1", state: "down", driver: null },
    flag(900_000, "s21.R1", { sku: "SKU2", hint: "s21.R1" }),
  ]);
  const timeline = buildTimeline(log);
  const moment = scene.moment(log, timeline, buildFloorState(log, timeline))!;
  expect(moment.flag?.t).toBe(900_000);
  const text = calloutAt(scene.callouts, 900_000, moment.t, moment)!.text(moment);
  expect(text).toContain("SKU2");
});

test("scene 5 is shown only when the models keep one that gains", () => {
  const five = sceneById(5)!;
  expect(sceneRefusal(five, null)).toContain("no model");
  expect(sceneRefusal(five, { kept: [] })).toContain("no model");
  expect(sceneRefusal(five, { kept: ["forecaster"] })).toBeNull();
  expect(sceneRefusal(sceneById(3)!, null)).toBeNull();
});

test("scene 5 names the forecast strip only when its run has forecasts", () => {
  const five = sceneById(5)!;
  if (five.kind !== "replay") throw new Error("scene 5 is a replay");
  const first = (log: ReturnType<typeof floorLog>) => {
    const timeline = buildTimeline(log);
    const moment = five.moment(log, timeline, buildFloorState(log, timeline))!;
    return calloutAt(five.callouts, moment.t, moment.t, moment)!.text(moment);
  };
  const flagsOnly = first(floorLog([flag(600_000, "s11.L1")]));
  expect(flagsOnly).not.toContain("forecast");
  expect(flagsOnly).toContain("ring");
  expect(first(floorLog([forecast(600_000, 3, 2)]))).toContain("forecast");
});
