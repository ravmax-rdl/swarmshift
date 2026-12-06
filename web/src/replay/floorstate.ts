// What the floor's layers and panels show at a time, beyond where each agent is: who is in
// each aisle, which tasks wait, which trucks stand at docks, the KPIs, each person's latest
// assignment, the supervisor's overrides and overflow placements. Built once per log.
import type {
  AssignEvent,
  FlagEvent,
  ForecastEvent,
  KpiEvent,
  OverrideEvent,
  PlaceEvent,
  RunLog,
  TaskCreatedEvent,
  TruckArriveEvent,
  TruckDepartEvent,
} from "../log/types";
import type { Timeline } from "./timeline";

// Swarmshift's default soft cap on people in an aisle (SwarmshiftParams.k_star), used for
// runs whose policy has none. tests/test_viewer_constants.py keeps the two in step.
export const DEFAULT_K_STAR = 3;
// How long an overflow placement stays marked on the floor, in simulated time.
export const PLACE_SHOWN_MS = 5 * 60_000;
// How long a flagged face stays outlined on the floor.
export const FLAG_SHOWN_MS = 5 * 60_000;

export type OccupancyLevel = "empty" | "below" | "at" | "above";

export function occupancyLevel(count: number, kStar: number): OccupancyLevel {
  if (count <= 0) return "empty";
  if (count < kStar) return "below";
  return count === kStar ? "at" : "above";
}

export interface TaskInfo {
  id: string;
  cls: TaskCreatedEvent["cls"];
  node: string | null;
  dock: string | null;
  sku: string | null;
  lines: number;
  due: number | null;
  created: number;
  visible: number; // when the WMS has it (Infinity if it never does)
  assigned: number | null;
  agent: string | null;
  ended: number | null; // done or cancelled
}

export interface Truck {
  dock: string;
  kind: "inbound" | "outbound";
  from: number;
  until: number; // when it leaves, or the shift's end if it doesn't
  pallets: number | null; // inbound: pallets on board
  departs: number | null; // outbound: its departure time, if known
  onTime: number | null; // outbound: orders on board on time and late, once it leaves
  late: number | null;
}

export interface FloorState {
  kStar: number;
  tasks: Map<string, TaskInfo>;
  kpiSeries: KpiEvent[];
  overrides: OverrideEvent[];
  // People on foot at each aisle's slots: the truth, not what the scans told the system.
  occupancy(tMs: number): Map<string, number>;
  // Created and not yet assigned, cancelled or done, oldest first.
  waitingTasks(tMs: number): TaskInfo[];
  trucksAt(tMs: number): Truck[];
  kpiAt(tMs: number): KpiEvent | null;
  assignAt(agent: string, tMs: number): AssignEvent | null;
  // Overflow placements made in the last PLACE_SHOWN_MS.
  placesAt(tMs: number): PlaceEvent[];
  // The anomaly detector's flags (log 1.7.0 on; none before), in time order.
  flags: FlagEvent[];
  // Flags so far, newest first.
  flagsAt(tMs: number): FlagEvent[];
  // Flags of the last FLAG_SHOWN_MS: their faces are outlined on the floor.
  flaggedAt(tMs: number): FlagEvent[];
  // The forecaster's predictions, one per WMS export tick, in time order.
  forecasts: ForecastEvent[];
  forecastAt(tMs: number): ForecastEvent | null;
}

// The last item whose t is <= tMs, or null.
function lastBy<T extends { t: number }>(items: T[], tMs: number): T | null {
  let lo = 0;
  let hi = items.length - 1;
  let found: T | null = null;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (items[mid]!.t <= tMs) {
      found = items[mid]!;
      lo = mid + 1;
    } else {
      hi = mid - 1;
    }
  }
  return found;
}

function outboundTrucks(departs: TruckDepartEvent[], dues: Map<string, number[]>, shiftMs: number): Truck[] {
  const trucks: Truck[] = [];
  const docks = new Set([...departs.map((d) => d.dock), ...dues.keys()]);
  for (const dock of docks) {
    let from = 0;
    for (const d of departs.filter((e) => e.dock === dock)) {
      trucks.push({
        dock,
        kind: "outbound",
        from,
        until: d.t,
        pallets: null,
        departs: d.t,
        onTime: d.orders_on_time,
        late: d.orders_late,
      });
      from = d.t;
    }
    // A truck still loading when the shift ends.
    const next = (dues.get(dock) ?? []).filter((due) => due > from).sort((a, b) => a - b)[0];
    if (next !== undefined) {
      trucks.push({
        dock,
        kind: "outbound",
        from,
        until: shiftMs,
        pallets: null,
        departs: next,
        onTime: null,
        late: null,
      });
    }
  }
  return trucks;
}

function inboundTrucks(arrivals: TruckArriveEvent[], tasks: TaskInfo[], shiftMs: number): Truck[] {
  return arrivals.map((a, i) => {
    // Its unload tasks: created at its dock from its arrival until the next truck there.
    const next = arrivals.slice(i + 1).find((b) => b.dock === a.dock)?.t ?? Infinity;
    const unloads = tasks.filter(
      (k) => k.cls === "unload" && k.dock === a.dock && k.created >= a.t && k.created < next,
    );
    const ends = unloads.map((k) => k.ended);
    const until = unloads.length && ends.every((e) => e !== null) ? Math.max(...(ends as number[])) : shiftMs;
    return {
      dock: a.dock,
      kind: "inbound",
      from: a.t,
      until,
      pallets: a.pallets,
      departs: null,
      onTime: null,
      late: null,
    };
  });
}

export function buildFloorState(log: RunLog, timeline: Timeline): FloorState {
  const { header, events } = log;
  const kStar = header.params?.policy?.k_star ?? DEFAULT_K_STAR;
  const tasks = new Map<string, TaskInfo>();
  const visible = new Map<string, number>();
  const assigns = new Map<string, AssignEvent[]>();
  const kpiSeries: KpiEvent[] = [];
  const overrides: OverrideEvent[] = [];
  const places: PlaceEvent[] = [];
  const flags: FlagEvent[] = [];
  const forecasts: ForecastEvent[] = [];
  const arrivals: TruckArriveEvent[] = [];
  const departs: TruckDepartEvent[] = [];
  const ended = (id: string, t: number) => {
    const task = tasks.get(id);
    if (task && task.ended === null) task.ended = t;
  };
  for (const e of events) {
    switch (e.type) {
      case "task_created":
        tasks.set(e.task, {
          id: e.task,
          cls: e.cls,
          node: e.node ?? null,
          dock: e.dock ?? null,
          sku: e.sku ?? null,
          lines: e.lines,
          due: e.due ?? null,
          created: e.t,
          visible: Infinity,
          assigned: null,
          agent: null,
          ended: null,
        });
        break;
      case "task_visible":
        if (!visible.has(e.task)) visible.set(e.task, e.t);
        break;
      case "assign": {
        const task = tasks.get(e.task);
        if (task && task.assigned === null) {
          task.assigned = e.t;
          task.agent = e.agent;
        }
        const list = assigns.get(e.agent) ?? [];
        list.push(e);
        assigns.set(e.agent, list);
        break;
      }
      case "task_done":
      case "task_cancelled":
        ended(e.task, e.t);
        break;
      case "kpi":
        kpiSeries.push(e);
        break;
      case "override":
        overrides.push(e);
        break;
      case "place":
        places.push(e);
        break;
      case "flag":
        flags.push(e);
        break;
      case "forecast":
        forecasts.push(e);
        break;
      case "truck_arrive":
        arrivals.push(e);
        break;
      case "truck_depart":
        departs.push(e);
        break;
    }
  }
  // Logs without task_visible events have the WMS see each task as it is created.
  for (const task of tasks.values()) task.visible = visible.size ? (visible.get(task.id) ?? Infinity) : task.created;
  const byTime = (a: { t: number }, b: { t: number }) => a.t - b.t;
  for (const list of [kpiSeries, overrides, places, flags, forecasts, arrivals, departs, ...assigns.values()])
    list.sort(byTime);
  const ordered = [...tasks.values()].sort((a, b) => a.created - b.created);

  const dues = new Map<string, number[]>();
  for (const task of ordered) {
    if (task.cls === "load" && task.dock !== null && task.due !== null)
      dues.set(task.dock, [...(dues.get(task.dock) ?? []), task.due]);
  }
  const trucks = [
    ...outboundTrucks(departs, dues, header.shift_ms),
    ...inboundTrucks(arrivals, ordered, header.shift_ms),
  ].sort((a, b) => a.dock.localeCompare(b.dock) || a.from - b.from);

  const aisleOf = new Map<string, string>();
  for (const aisle of header.layout.aisles) for (const slot of aisle.slots) aisleOf.set(slot, aisle.id);
  const people = header.agents.filter((a) => a.kind === "picker" && a.absent !== true).map((a) => a.id);

  return {
    kStar,
    tasks,
    kpiSeries,
    overrides,
    occupancy(tMs) {
      const counts = new Map(header.layout.aisles.map((a) => [a.id, 0]));
      for (const id of people) {
        if (timeline.ridingAt(id, tMs)) continue;
        const aisle = aisleOf.get(timeline.nodeAt(id, tMs));
        if (aisle) counts.set(aisle, counts.get(aisle)! + 1);
      }
      return counts;
    },
    waitingTasks(tMs) {
      return ordered.filter(
        (k) => k.created <= tMs && (k.assigned === null || tMs < k.assigned) && (k.ended === null || tMs < k.ended),
      );
    },
    trucksAt(tMs) {
      return trucks.filter((tr) => tr.from <= tMs && tMs < tr.until);
    },
    kpiAt(tMs) {
      return lastBy(kpiSeries, tMs);
    },
    assignAt(agent, tMs) {
      return lastBy(assigns.get(agent) ?? [], tMs);
    },
    placesAt(tMs) {
      return places.filter((p) => p.t <= tMs && tMs < p.t + PLACE_SHOWN_MS);
    },
    flags,
    flagsAt(tMs) {
      return flags.filter((f) => f.t <= tMs).reverse();
    },
    flaggedAt(tMs) {
      return flags.filter((f) => f.t <= tMs && tMs < f.t + FLAG_SHOWN_MS);
    },
    forecasts,
    forecastAt(tMs) {
      return lastBy(forecasts, tMs);
    },
  };
}
