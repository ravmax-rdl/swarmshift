// A small hand-built floor for the replay and panel tests.
//
//   x1 ----- x2        back cross-aisle
//   |        |
//   s12      s22       slots, A1 and A2
//   s11      s21
//   |        |
//   e1 ----- e2        front cross-aisle
//   dp   D1   D2       depot and two docks
import type { RunHeader, RunLog } from "../src/log/types";

export type Event = RunLog["events"][number];

export function floorHeader(overrides: Partial<RunHeader> = {}): RunHeader {
  return {
    schema_version: "1.6.0",
    shift_start: "06:00",
    shift_ms: 3_600_000,
    run: { scenario: "t", policy: "fifo", seed: 0 },
    params_hash: "0000000000000000",
    params: null,
    assumptions: { picker_speed_mps: 1 },
    layout: {
      name: "t",
      bay_width_m: 2,
      overflow: null,
      aisles: [
        { id: "A1", entry: "e1", exit: "x1", slots: ["s11", "s12"] },
        { id: "A2", entry: "e2", exit: "x2", slots: ["s21", "s22"] },
      ],
      nodes: [
        { id: "dp", x: 0, y: -4, kind: "depot" },
        { id: "D1", x: 4, y: -6, kind: "dock" },
        { id: "D2", x: 8, y: -6, kind: "dock" },
        { id: "e1", x: 0, y: 0, kind: "end" },
        { id: "s11", x: 0, y: 2, kind: "slot" },
        { id: "s12", x: 0, y: 4, kind: "slot" },
        { id: "x1", x: 0, y: 6, kind: "end" },
        { id: "e2", x: 10, y: 0, kind: "end" },
        { id: "s21", x: 10, y: 2, kind: "slot" },
        { id: "s22", x: 10, y: 4, kind: "slot" },
        { id: "x2", x: 10, y: 6, kind: "end" },
      ],
    },
    agents: [
      { id: "W01", kind: "picker", licences: ["pick"], group: "permanent", start_node: "dp", absent: null },
      { id: "W02", kind: "picker", licences: ["pick"], group: "temporary", start_node: "dp", absent: null },
      { id: "W03", kind: "picker", licences: ["pick", "reach"], group: "permanent", start_node: "dp", absent: null },
      { id: "R1", kind: "reach_truck", licences: [], group: null, start_node: "dp", absent: null },
    ],
    ...overrides,
  };
}

export function floorLog(events: Event[], header: Partial<RunHeader> = {}): RunLog {
  return {
    header: floorHeader(header),
    events: [...events].sort((a, b) => a.t - b.t),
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

export const move = (agent: string, t: number, t1: number, path: string[]): Event => ({
  type: "move",
  t,
  t1,
  agent,
  path,
});

export const created = (
  task: string,
  t: number,
  more: Partial<{
    cls: "pick" | "replenish" | "putaway" | "unload" | "load" | "count";
    node: string | null;
    dock: string | null;
    due: number | null;
  }> = {},
): Event => ({
  type: "task_created",
  t,
  task,
  cls: more.cls ?? "replenish",
  node: more.node === undefined ? "s11" : more.node,
  dock: more.dock ?? null,
  due: more.due ?? null,
  sku: "SKU1",
  lines: 1,
});

export const assign = (
  task: string,
  agent: string,
  t: number,
  scores: Record<string, number> = {},
  reason = "why",
): Event => ({
  type: "assign",
  t,
  task,
  agent,
  policy: "fifo",
  reason,
  scores,
});

export const kpi = (t: number, more: Partial<Record<string, number | null>> = {}): Event =>
  ({
    type: "kpi",
    t,
    blocked_ms: 0,
    idle_people_ms: null,
    idle_vehicles_ms: null,
    idle_while_queued_ms: 0,
    orders_late: null,
    orders_on_time: null,
    tasks_done: 0,
    tasks_waiting: 0,
    wrong_location_picks: null,
    ...more,
  }) as Event;

export const flag = (t: number, location: string, more: Partial<Record<string, unknown>> = {}): Event =>
  ({
    type: "flag",
    t,
    scan_t: t - 60_000,
    agent: "W01",
    kind: "pick",
    location,
    sku: "SKU1",
    rule: true,
    model: false,
    score: null,
    hint: location,
    count: "CC0001",
    ...more,
  }) as Event;

export const forecast = (t: number, predicted: number, actual: number, baseline = 1): Event => ({
  type: "forecast",
  t,
  horizon_ms: 1_800_000,
  predicted: { pick: predicted, unload: 0 },
  baseline: { pick: baseline, unload: 0 },
  actual: { pick: actual, unload: 0 },
});
