import { expect, test } from "bun:test";
import { loadLogFromBytes } from "../src/log/load";
import type { RunLog } from "../src/log/types";
import { buildTimeline } from "../src/replay/timeline";

// Nodes: s(-5,0) start, a(0,0), b(10,0), c(10,10). One leg a→b→c from 5 s to 25 s (20 m at 1 m/s).
function syntheticLog(): RunLog {
  return {
    header: {
      schema_version: "0.1.0",
      shift_start: "06:00",
      shift_ms: 60_000,
      run: { scenario: "t", policy: "fifo", seed: 0 },
      params_hash: "0000000000000000",
      params: null,
      assumptions: { picker_speed_mps: 1 },
      layout: {
        name: "t",
        bay_width_m: 2,
        aisles: [],
        overflow: null,
        nodes: [
          { id: "s", x: -5, y: 0, kind: "depot" },
          { id: "a", x: 0, y: 0, kind: "end" },
          { id: "b", x: 10, y: 0, kind: "end" },
          { id: "c", x: 10, y: 10, kind: "end" },
        ],
      },
      agents: [
        {
          id: "P1",
          kind: "picker",
          licences: ["pick"],
          group: "permanent",
          start_node: "s",
          absent: null,
        },
      ],
    },
    events: [
      {
        type: "move",
        t: 5_000,
        t1: 25_000,
        agent: "P1",
        path: ["a", "b", "c"],
      },
      {
        type: "wait",
        t: 30_000,
        t1: 35_000,
        agent: "P1",
        reason: "slot",
        node: "c",
      },
      {
        type: "pick",
        t: 36_000,
        t1: 40_000,
        agent: "P1",
        task: "T1",
        sku: "S1",
        node: "c",
        face: null,
        wrong_location: null,
      },
    ],
    summary: {
      idle_while_queued_ms: 0,
      blocked_ms: 0,
      tasks_created: 0,
      tasks_done: 0,
      tasks_unfinished: 0,
      idle_people_ms: null,
      idle_vehicles_ms: null,
      orders_due: null,
      orders_on_time: null,
      orders_late: null,
      wrong_location_picks: null,
      unseen_picker_catches: null,
      groups: null,
    },
  };
}

test("interpolates along a multi-segment leg at constant speed", () => {
  const tl = buildTimeline(syntheticLog());
  expect(tl.positionAt("P1", 15_000)).toEqual({ x: 10, y: 0 });
  expect(tl.positionAt("P1", 20_000)).toEqual({ x: 10, y: 5 });
  expect(tl.stateAt("P1", 15_000)).toBe("moving");
});

test("before the first leg the agent is at its start node, after it at the last node", () => {
  const tl = buildTimeline(syntheticLog());
  expect(tl.positionAt("P1", 0)).toEqual({ x: -5, y: 0 });
  expect(tl.stateAt("P1", 0)).toBe("idle");
  expect(tl.positionAt("P1", 27_000)).toEqual({ x: 10, y: 10 });
});

test("waits and picks hold position and report their state", () => {
  const tl = buildTimeline(syntheticLog());
  expect(tl.positionAt("P1", 32_000)).toEqual({ x: 10, y: 10 });
  expect(tl.stateAt("P1", 32_000)).toBe("blocked"); // held for a slot, as KPI 2 counts it
  expect(tl.stateAt("P1", 38_000)).toBe("picking");
  expect(tl.stateAt("P1", 45_000)).toBe("idle");
});

test("the golden log gives finite positions for every agent across the shift", async () => {
  const bytes = new Uint8Array(
    await Bun.file("../tests/golden/tiny-fifo-0.json.gz").arrayBuffer(),
  );
  const log = await loadLogFromBytes(bytes);
  const tl = buildTimeline(log);
  expect(tl.durationMs).toBe(log.header.shift_ms);
  expect(tl.agents).toEqual(["W01", "W02", "W03"]);
  for (let t = 0; t <= tl.durationMs; t += 60_000) {
    for (const agent of tl.agents) {
      const p = tl.positionAt(agent, t);
      expect(Number.isFinite(p.x) && Number.isFinite(p.y)).toBe(true);
    }
  }
});

test("a gate is open until a gate event closes it", () => {
  const log = syntheticLog();
  log.events.push(
    { type: "gate", t: 10_000, aisle: "A01", state: "closed" },
    { type: "gate", t: 20_000, aisle: "A01", state: "open" },
  );
  const tl = buildTimeline(log);
  expect(
    [5_000, 10_000, 15_000, 20_000].map((t) => tl.gateAt("A01", t)),
  ).toEqual(["open", "closed", "closed", "open"]);
  expect(tl.gateAt("A02", 15_000)).toBe("open");
});

test("a 1.1.0 log without gate events shows every gate open", async () => {
  const base = syntheticLog();
  const log = { ...base, header: { ...base.header, schema_version: "1.1.0" } };
  const loaded = await loadLogFromBytes(
    new TextEncoder().encode(JSON.stringify(log)),
  );
  expect(buildTimeline(loaded).gateAt("A01", 30_000)).toBe("open");
});

// P1 takes RT1 at s at 10 s, rides it a→b→c from 12 s to 32 s, lowers at c, parks at 50 s.
function ridingLog(): RunLog {
  const log = syntheticLog();
  log.header.agents.push({
    id: "RT1",
    kind: "reach_truck",
    licences: [],
    group: null,
    start_node: "s",
    absent: null,
  });
  log.events = [
    { type: "move", t: 0, t1: 5_000, agent: "P1", path: ["s", "a"] },
    {
      type: "vehicle",
      t: 10_000,
      vehicle: "RT1",
      state: "taken",
      driver: "P1",
    },
    {
      type: "move",
      t: 12_000,
      t1: 32_000,
      agent: "RT1",
      path: ["a", "b", "c"],
    },
    {
      type: "handle",
      t: 33_000,
      t1: 73_000,
      agent: "RT1",
      task: "RP0001",
      node: "c",
      action: "lower",
    },
    {
      type: "vehicle",
      t: 80_000,
      vehicle: "RT1",
      state: "parked",
      driver: null,
    },
  ];
  return log;
}

test("riding person is hidden between taken and parked", () => {
  const tl = buildTimeline(ridingLog());
  expect(
    [5_000, 10_000, 40_000, 79_999, 80_000].map((t) => tl.ridingAt("P1", t)),
  ).toEqual([null, "RT1", "RT1", "RT1", null]);
  expect(tl.ridingAt("RT1", 40_000)).toBeNull();
});

test("vehicles are listed with their kind", () => {
  const tl = buildTimeline(ridingLog());
  expect(tl.agents).toEqual(["P1", "RT1"]);
  expect(tl.agents.map((a) => tl.kindOf(a))).toEqual(["picker", "reach_truck"]);
});

test("handling is a state of its own", () => {
  const tl = buildTimeline(ridingLog());
  expect(tl.stateAt("RT1", 50_000)).toBe("handling");
  expect(tl.stateAt("RT1", 75_000)).toBe("idle");
});

test("a vehicle faces along its leg, and keeps the last heading when it stops", () => {
  const tl = buildTimeline(ridingLog());
  expect(tl.headingAt("RT1", 15_000)).toBeCloseTo(0, 6); // a→b runs along +x
  expect(tl.headingAt("RT1", 30_000)).toBeCloseTo(Math.PI / 2, 6); // b→c runs along +y
  expect(tl.headingAt("RT1", 50_000)).toBeCloseTo(Math.PI / 2, 6);
  expect(tl.headingAt("RT1", 0)).toBe(0);
});

test("gate states include truck and backout", () => {
  const log = syntheticLog();
  log.events.push(
    { type: "gate", t: 10_000, aisle: "A01", state: "truck" },
    { type: "gate", t: 20_000, aisle: "A01", state: "backout" },
  );
  const tl = buildTimeline(log);
  expect([tl.gateAt("A01", 15_000), tl.gateAt("A01", 25_000)]).toEqual([
    "truck",
    "backout",
  ]);
});

test("a 1.2.0 log still replays", async () => {
  const bytes = new Uint8Array(
    await Bun.file("../tests/fixtures/log-1.2.0.json.gz").arrayBuffer(),
  );
  const log = await loadLogFromBytes(bytes);
  expect(log.header.schema_version).toBe("1.2.0");
  const tl = buildTimeline(log);
  for (const agent of tl.agents) {
    expect(tl.kindOf(agent)).toBe("picker");
    expect(tl.ridingAt(agent, 600_000)).toBeNull();
    const p = tl.positionAt(agent, 600_000);
    expect(Number.isFinite(p.x) && Number.isFinite(p.y)).toBe(true);
  }
});

test("the full-floor golden replays every agent, vehicles included", async () => {
  const bytes = new Uint8Array(
    await Bun.file(
      "../tests/golden/tiny-full-swarmshift-0.json.gz",
    ).arrayBuffer(),
  );
  const tl = buildTimeline(await loadLogFromBytes(bytes));
  expect(tl.agents.filter((a) => tl.kindOf(a) !== "picker")).toEqual([
    "FL1",
    "RT1",
  ]);
  const riders = new Set<string>();
  for (let t = 0; t <= tl.durationMs; t += 30_000) {
    for (const agent of tl.agents) {
      const v = tl.ridingAt(agent, t);
      if (v) riders.add(`${agent}:${v}`);
    }
  }
  expect([...riders].sort()).toEqual(["W04:RT1", "W05:FL1"]);
});

test("a break wait reads as break, and a radio-in as idle", () => {
  const log = syntheticLog();
  log.events.push(
    {
      type: "wait",
      t: 45_000,
      t1: 50_000,
      agent: "P1",
      reason: "break",
      node: "c",
    },
    {
      type: "wait",
      t: 52_000,
      t1: 55_000,
      agent: "P1",
      reason: "radio",
      node: "c",
    },
  );
  const tl = buildTimeline(log);
  expect([32_000, 47_000, 53_000].map((t) => tl.stateAt("P1", t))).toEqual([
    "blocked",
    "break",
    "idle",
  ]);
});

test("a wrong-location pick reads as searching", () => {
  const log = syntheticLog();
  log.events.push({
    type: "pick",
    t: 42_000,
    t1: 44_000,
    agent: "P1",
    task: "T1",
    sku: "S2",
    node: "c",
    face: "A01.s03.L1",
    wrong_location: true,
  });
  const tl = buildTimeline(log);
  expect([38_000, 43_000].map((t) => tl.stateAt("P1", t))).toEqual([
    "picking",
    "searching",
  ]);
});

test("a vehicle is down between down and up", () => {
  const log = ridingLog();
  log.events.push(
    { type: "vehicle", t: 85_000, vehicle: "RT1", state: "down", driver: null },
    {
      type: "vehicle",
      t: 90_000,
      vehicle: "RT1",
      state: "reported_down",
      driver: null,
    },
    { type: "vehicle", t: 100_000, vehicle: "RT1", state: "up", driver: null },
    {
      type: "vehicle",
      t: 110_000,
      vehicle: "RT1",
      state: "down",
      driver: null,
    },
  );
  const tl = buildTimeline(log);
  expect(
    [84_000, 87_000, 95_000, 101_000, 120_000].map((t) => tl.stateAt("RT1", t)),
  ).toEqual(["idle", "down", "down", "idle", "down"]);
});

test("absent agents are hidden", () => {
  const log = syntheticLog();
  log.header.agents.push({
    id: "P2",
    kind: "picker",
    licences: ["pick"],
    group: "permanent",
    start_node: "s",
    absent: true,
  });
  const tl = buildTimeline(log);
  expect([tl.absent("P1"), tl.absent("P2")]).toEqual([false, true]);
});

test("a 1.3.0 log still replays", async () => {
  const bytes = new Uint8Array(
    await Bun.file("../tests/fixtures/log-1.3.0.json.gz").arrayBuffer(),
  );
  const log = await loadLogFromBytes(bytes);
  expect(log.header.schema_version).toBe("1.3.0");
  const tl = buildTimeline(log);
  expect(tl.agents.some((a) => tl.absent(a))).toBe(false);
  const states = new Set<string>();
  for (let t = 0; t <= tl.durationMs; t += 15_000) {
    for (const agent of tl.agents) states.add(tl.stateAt(agent, t));
  }
  expect(
    states.has("searching") || states.has("down") || states.has("break"),
  ).toBe(false);
  expect(states.has("moving")).toBe(true);
});

test("a wait the sim counts as blocked reads as blocked; waiting for work or a vehicle as waiting", () => {
  const log = syntheticLog();
  const at = (reason: "gate" | "entry" | "truck" | "assignment" | "vehicle", t: number) =>
    log.events.push({ type: "wait", t, t1: t + 1000, agent: "P1", reason, node: "c" });
  at("gate", 60_000);
  at("entry", 62_000);
  at("truck", 64_000);
  at("assignment", 66_000);
  at("vehicle", 68_000);
  const tl = buildTimeline(log);
  expect([60_500, 62_500, 64_500, 66_500, 68_500].map((t) => tl.stateAt("P1", t))).toEqual([
    "blocked",
    "blocked",
    "blocked",
    "waiting",
    "waiting",
  ]);
});
