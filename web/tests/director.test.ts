import { expect, test } from "bun:test";
import {
  aisleFocus,
  calloutAt,
  firstDown,
  firstGateClosed,
  firstOverCap,
  firstUnseenCatch,
  nextAssign,
} from "../src/director/anchors";
import { SCENES, sceneById } from "../src/director/scenes";
import { buildFloorState } from "../src/replay/floorstate";
import { buildTimeline } from "../src/replay/timeline";
import { assign, floorHeader, floorLog, move } from "./fixtures";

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
  expect(sceneById(5)).toBeNull(); // the forecast scene waits for a model that gains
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
