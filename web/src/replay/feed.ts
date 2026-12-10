// What the viewer's rails say about a run at a time, from the log alone: the dispatcher's
// queue and its latest calls, the live events feed, the notable moments marked on the
// timeline, and who is in, and queued at, each aisle.
import type { GateEvent, LogLayout, RunLog } from "../log/types";
import type { FloorState, TaskInfo } from "./floorstate";
import type { Timeline } from "./timeline";

export const CLASS_LABEL: Record<TaskInfo["cls"], string> = {
  pick: "Pick",
  replenish: "Replen",
  putaway: "Put",
  unload: "Unload",
  load: "Load",
  count: "Count",
};

// "00:42" (minutes and seconds) under an hour, "1:02:05" past it.
export function formatAge(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000));
  const pad = (n: number) => String(n).padStart(2, "0");
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  return h ? `${h}:${pad(m)}:${pad(s % 60)}` : `${pad(m)}:${pad(s % 60)}`;
}

export interface DispatchRow {
  task: TaskInfo;
  agent: string | null; // who it went to; null while it waits
  p: number | null; // Swarmshift's P for the task's class when it was given; other policies log none
  ageMs: number; // since the WMS had it
}

// The dispatcher at a time: its latest calls, newest first, and the queue the WMS holds,
// oldest first. A task the WMS doesn't have yet isn't queued.
export function dispatcherRows(floor: FloorState, tMs: number, recent = 5): { assigned: DispatchRow[]; waiting: DispatchRow[] } {
  const given = [...floor.tasks.values()]
    .filter((k) => k.assigned !== null && k.assigned <= tMs)
    .sort((a, b) => b.assigned! - a.assigned! || b.id.localeCompare(a.id))
    .slice(0, recent);
  const assigned = given.map((task) => {
    const call = task.agent ? floor.assignAt(task.agent, task.assigned!) : null;
    const p = call?.task === task.id ? (call.scores[`P.${task.cls}`] ?? null) : null;
    return { task, agent: task.agent, p, ageMs: task.assigned! - task.visible };
  });
  const waiting = floor
    .waitingTasks(tMs)
    .filter((k) => k.visible <= tMs)
    .map((task) => ({ task, agent: null, p: null, ageMs: tMs - task.visible }));
  return { assigned, waiting };
}

// The events feed's kinds. Severity marks the timeline: an alert is red, a call (the
// policy's or the supervisor's) orange, routine dock traffic grey; the rest are too
// frequent to mark.
export type FeedKind = "assign" | "gate" | "truck-in-aisle" | "flag" | "place" | "down" | "up" | "dock" | "override" | "cancel" | "catch";
export type Severity = "routine" | "call" | "alert";

export const SEVERITY: Partial<Record<FeedKind, Severity>> = {
  flag: "alert",
  down: "alert",
  catch: "alert",
  place: "call",
  override: "call",
  dock: "routine",
  up: "routine",
  cancel: "routine",
};

export interface FeedItem {
  t: number;
  kind: FeedKind;
  text: string;
  agent: string | null; // the worker or vehicle it is about, to select on click
}

const p2 = (p: number | undefined) => (p === undefined ? "" : ` (P ${p.toFixed(2)})`);

// Every event the feed can show, in time order. Built once per log.
export function buildFeed(log: RunLog, floor: FloorState): FeedItem[] {
  const items: FeedItem[] = [];
  const push = (t: number, kind: FeedKind, text: string, agent: string | null = null) => items.push({ t, kind, text, agent });
  for (const e of log.events) {
    switch (e.type) {
      case "assign": {
        const cls = floor.tasks.get(e.task)?.cls;
        push(e.t, "assign", `${e.agent} took ${e.task}${p2(cls ? e.scores[`P.${cls}`] : undefined)}`, e.agent);
        break;
      }
      case "gate":
        if (e.state === "closed") push(e.t, "gate", `Aisle ${e.aisle} gated at the cap`);
        else if (e.state === "truck") push(e.t, "truck-in-aisle", `Truck in aisle ${e.aisle}, pickers held`);
        break;
      case "flag":
        push(e.t, "flag", `Scan of ${e.sku} at ${e.location} doesn't fit the stock record`, e.agent);
        break;
      case "place":
        push(e.t, "place", `Overflow pallet of ${e.sku} to ${e.slots.join(", ")}`);
        break;
      case "vehicle":
        if (e.state === "down") push(e.t, "down", `${e.vehicle} broke down`, e.vehicle);
        else if (e.state === "up") push(e.t, "up", `${e.vehicle} back in service`, e.vehicle);
        break;
      case "truck_arrive":
        push(e.t, "dock", `Inbound truck at ${e.dock}, ${e.pallets} pallets`);
        break;
      case "truck_depart":
        push(e.t, "dock", `Truck left ${e.dock}: ${e.orders_on_time} orders on time, ${e.orders_late} late`);
        break;
      case "override":
        push(e.t, "override", `Override ${e.applied ? "applied" : "rejected"}: ${e.reason}`);
        break;
      case "task_cancelled":
        push(e.t, "cancel", `${e.task} cancelled: ${e.reason}`);
        break;
      case "safety_check":
        if (e.unseen.length)
          push(e.t, "catch", `${e.truck}'s driver found ${e.unseen.join(", ")} in aisle ${e.aisle}, unscanned`, e.truck);
        break;
    }
  }
  return items.sort((a, b) => a.t - b.t);
}

// The last n items up to a time, newest first.
export function feedAt(feed: FeedItem[], tMs: number, n: number): FeedItem[] {
  let end = 0;
  while (end < feed.length && feed[end]!.t <= tMs) end++;
  return feed.slice(Math.max(0, end - n), end).reverse();
}

const RANK: Record<Severity, number> = { routine: 1, call: 2, alert: 3 };

// The timeline's marks: the shift cut into equal bins, each marked by its most severe item.
export function timelineMarks(feed: FeedItem[], durationMs: number, bins: number): (Severity | null)[] {
  const marks: (Severity | null)[] = Array.from({ length: bins }, () => null);
  for (const item of feed) {
    const severity = SEVERITY[item.kind];
    if (!severity || durationMs <= 0) continue;
    const i = Math.min(bins - 1, Math.floor((item.t / durationMs) * bins));
    const was = marks[i];
    if (!was || RANK[severity] > RANK[was]) marks[i] = severity;
  }
  return marks;
}

// The next marked moment after a time, or the previous one before it: the timeline's skip
// buttons. A small margin keeps skipping back from landing on the item just passed.
export function skipTo(feed: FeedItem[], tMs: number, direction: 1 | -1): number | null {
  const marked = feed.filter((item) => SEVERITY[item.kind]);
  if (direction > 0) return marked.find((item) => item.t > tMs)?.t ?? null;
  for (let i = marked.length - 1; i >= 0; i--) if (marked[i]!.t < tMs - 1000) return marked[i]!.t;
  return null;
}

// The people held at an aisle's ends: waits for the gate, the entry or a truck inside.
export function aisleQueues(log: RunLog): Map<string, { t: number; t1: number }[]> {
  const aisleAt = new Map<string, string>();
  for (const a of log.header.layout.aisles) {
    aisleAt.set(a.entry, a.id);
    aisleAt.set(a.exit, a.id);
  }
  const queues = new Map<string, { t: number; t1: number }[]>();
  for (const e of log.events) {
    if (e.type !== "wait" || (e.reason !== "gate" && e.reason !== "entry" && e.reason !== "truck")) continue;
    const aisle = aisleAt.get(e.node);
    if (!aisle) continue;
    const list = queues.get(aisle) ?? [];
    list.push({ t: e.t, t1: e.t1 });
    queues.set(aisle, list);
  }
  return queues;
}

export interface AisleRow {
  id: string;
  count: number; // people on foot in it
  gate: GateEvent["state"];
  queue: number; // people held at its ends
}

// The aisles worth watching at a time: gated ones first, then the fullest.
export function aisleRows(
  layout: LogLayout,
  floor: FloorState,
  timeline: Timeline,
  queues: Map<string, { t: number; t1: number }[]>,
  tMs: number,
  n: number,
): AisleRow[] {
  const counts = floor.occupancy(tMs);
  const rows = layout.aisles.map((a) => ({
    id: a.id,
    count: counts.get(a.id) ?? 0,
    gate: timeline.gateAt(a.id, tMs),
    queue: (queues.get(a.id) ?? []).filter((w) => w.t <= tMs && tMs < w.t1).length,
  }));
  const held = (r: AisleRow) => (r.gate === "closed" || r.gate === "truck" || r.gate === "backout" ? 1 : 0);
  return rows
    .filter((r) => r.count > 0 || held(r) || r.queue > 0)
    .sort((a, b) => held(b) - held(a) || b.count - a.count || b.queue - a.queue || a.id.localeCompare(b.id))
    .slice(0, n);
}

// The heat view: for each aisle, the share of the shift so far it spent at or over the cap,
// sampled every stepMs. Built when the view is first opened.
export interface Heat {
  stepMs: number;
  atCap: Map<string, Uint8Array>; // 1 where the aisle was at or over the cap at that sample
}

export function buildHeat(layout: LogLayout, floor: FloorState, durationMs: number, stepMs = 60_000): Heat {
  const samples = Math.floor(durationMs / stepMs) + 1;
  const atCap = new Map(layout.aisles.map((a) => [a.id, new Uint8Array(samples)]));
  for (let i = 0; i < samples; i++) {
    for (const [aisle, count] of floor.occupancy(i * stepMs)) if (count >= floor.kStar) atCap.get(aisle)![i] = 1;
  }
  return { stepMs, atCap };
}

export function heatShare(heat: Heat, aisle: string, tMs: number): number {
  const samples = heat.atCap.get(aisle);
  if (!samples) return 0;
  const upto = Math.min(samples.length, Math.floor(tMs / heat.stepMs) + 1);
  let n = 0;
  for (let i = 0; i < upto; i++) n += samples[i]!;
  return upto ? n / upto : 0;
}
