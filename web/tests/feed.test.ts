import { expect, test } from "bun:test";
import { buildFloorState } from "../src/replay/floorstate";
import {
  aisleQueues,
  aisleRows,
  buildFeed,
  buildHeat,
  dispatcherRows,
  feedAt,
  formatAge,
  heatShare,
  skipTo,
  timelineMarks,
} from "../src/replay/feed";
import { buildTimeline } from "../src/replay/timeline";
import { assign, created, type Event, flag, floorLog, move } from "./fixtures";

const gate = (t: number, aisle: string, state: "open" | "closed" | "truck" | "backout"): Event => ({ type: "gate", t, aisle, state });
const wait = (agent: string, t: number, t1: number, node: string, reason = "gate"): Event =>
  ({ type: "wait", t, t1, agent, node, reason }) as Event;

function build(events: Event[]) {
  const log = floorLog(events);
  const timeline = buildTimeline(log);
  return { log, timeline, floor: buildFloorState(log, timeline) };
}

test("ages read as minutes and seconds, with hours past the hour", () => {
  expect(formatAge(42_000)).toBe("00:42");
  expect(formatAge(61 * 60_000 + 5_000)).toBe("1:01:05");
  expect(formatAge(-5)).toBe("00:00");
});

test("the dispatcher lists its latest calls with their P, then the queue oldest first", () => {
  const { floor } = build([
    created("T1", 0, { cls: "pick" }),
    created("T2", 10_000, { cls: "pick" }),
    created("T3", 20_000, { cls: "replenish" }),
    assign("T1", "W01", 30_000, { "P.pick": 0.81, "s.pick": 4.1, "theta.pick": 2 }),
  ]);
  const { assigned, waiting } = dispatcherRows(floor, 60_000);
  expect(assigned.map((r) => [r.task.id, r.agent, r.p, r.ageMs])).toEqual([["T1", "W01", 0.81, 30_000]]);
  expect(waiting.map((r) => [r.task.id, r.ageMs])).toEqual([
    ["T2", 50_000],
    ["T3", 40_000],
  ]);
});

test("a policy that logs no P shows none", () => {
  const { floor } = build([created("T1", 0, { cls: "pick" }), assign("T1", "W01", 1000)]);
  expect(dispatcherRows(floor, 2000).assigned[0]!.p).toBeNull();
});

test("the feed says what happened, newest first, and skips the gate opening", () => {
  const { log, floor } = build([
    created("T1", 0, { cls: "pick" }),
    assign("T1", "W01", 1000, { "P.pick": 0.5, "s.pick": 1, "theta.pick": 1 }),
    gate(2000, "A1", "closed"),
    gate(3000, "A1", "open"),
    flag(4000, "s11"),
  ]);
  const feed = buildFeed(log, floor);
  expect(feedAt(feed, 10_000, 5).map((f) => f.text)).toEqual([
    "Scan of SKU1 at s11 doesn't fit the stock record",
    "Aisle A1 gated at the cap",
    "W01 took T1 (P 0.50)",
  ]);
  expect(feedAt(feed, 2500, 1).map((f) => f.kind)).toEqual(["gate"]);
});

test("the timeline marks each bin by its most severe item, and skips between marks", () => {
  const { log, floor } = build([
    gate(100_000, "A1", "closed"), // too frequent to mark
    flag(200_000, "s11"),
    { type: "truck_arrive", t: 210_000, dock: "D1", pallets: 4 },
    { type: "truck_arrive", t: 3_000_000, dock: "D1", pallets: 4 },
  ]);
  const feed = buildFeed(log, floor);
  const marks = timelineMarks(feed, 3_600_000, 12);
  expect(marks[0]).toBe("alert"); // the flag outranks the truck in the same bin
  expect(marks[10]).toBe("routine");
  expect(marks.filter(Boolean)).toHaveLength(2);
  expect(skipTo(feed, 0, 1)).toBe(200_000);
  expect(skipTo(feed, 3_000_000, -1)).toBe(210_000);
  expect(skipTo(feed, 3_000_000, 1)).toBeNull();
});

test("aisle rows put a gated aisle first and count the people held at its ends", () => {
  const { log, timeline, floor } = build([
    move("W01", 0, 2000, ["dp", "e1", "s11"]),
    move("W02", 0, 2000, ["dp", "e2", "s21"]),
    move("W03", 0, 2000, ["dp", "e2", "s22"]),
    gate(3000, "A1", "closed"),
    wait("R1", 3000, 9000, "e1"),
  ]);
  const rows = aisleRows(log.header.layout, floor, timeline, aisleQueues(log), 5000, 4);
  expect(rows).toEqual([
    { id: "A1", count: 1, gate: "closed", queue: 1 },
    { id: "A2", count: 2, gate: "open", queue: 0 },
  ]);
});

test("heat is the share of the shift so far an aisle spent at the cap", () => {
  const { log, floor } = build([
    move("W01", 0, 1000, ["dp", "e1", "s11"]),
    move("W02", 0, 1000, ["dp", "e1", "s12"]),
    move("W01", 120_000, 121_000, ["s11", "e1", "dp"]),
  ]);
  const capped = { ...floor, kStar: 2 }; // so W01 and W02 fill A1
  const heat = buildHeat(log.header.layout, capped, 240_000);
  expect(heatShare(heat, "A1", 60_000)).toBe(0.5); // samples at 0 (still walking) and 60 s
  expect(heatShare(heat, "A1", 240_000)).toBe(0.4); // 60 s and 120 s of five samples
  expect(heatShare(heat, "A2", 240_000)).toBe(0);
});
