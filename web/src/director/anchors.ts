// Director scenes start at moments found in the log, not at fixed times, so a scene still
// shows its event when the simulation changes: the first aisle past the cap, the first gate
// to close, a worker's next assignment, the driver's check catching an unseen picker, a
// vehicle breaking down, the anomaly detector's first flag.
import type { Focus } from "../floor/draw";
import type { LogLayout, RunLog } from "../log/types";
import type { FloorState } from "../replay/floorstate";
import type { Timeline } from "../replay/timeline";

export interface Moment {
  t: number;
  aisle?: string;
  agent?: string;
  vehicle?: string;
  sku?: string;
  location?: string;
  hint?: string | null;
  flag?: Moment; // a second moment in the same scene: the first flag after it starts
  forecasts?: boolean; // the run logged forecasts, so the replay shows the forecast strip
  kStar?: number; // the cap the run used
}

export interface Callout {
  from: number; // ms of simulated time from the scene's moment (negative: before it)
  // A time of its own (absolute ms), in place of `from`; null skips the callout.
  at?(moment: Moment): number | null;
  text(moment: Moment): string;
}

// The first sampled time an aisle holds more people on foot than the cap.
export function firstOverCap(log: RunLog, timeline: Timeline, floor: FloorState, stepMs = 5_000): Moment | null {
  for (let t = 0; t <= log.header.shift_ms; t += stepMs) {
    for (const [aisle, count] of floor.occupancy(t)) if (count > floor.kStar) return { t, aisle };
  }
  return null;
}

export function firstGateClosed(log: RunLog, afterMs = 0): Moment | null {
  const e = log.events.find((e) => e.type === "gate" && e.state === "closed" && e.t >= afterMs);
  return e && e.type === "gate" ? { t: e.t, aisle: e.aisle } : null;
}

// The next assignment whose scores carry thresholds (Swarmshift's), preferring one where the
// worker weighed two classes or more, which makes a fuller reason card.
export function nextAssign(log: RunLog, afterMs: number): Moment | null {
  const classes = (scores: Record<string, number>) => Object.keys(scores).filter((k) => k.startsWith("P.")).length;
  let fallback: Moment | null = null;
  for (const e of log.events) {
    if (e.type !== "assign" || e.t < afterMs) continue;
    const n = classes(e.scores);
    if (n >= 2) return { t: e.t, agent: e.agent };
    if (n === 1 && !fallback) fallback = { t: e.t, agent: e.agent };
  }
  return fallback;
}

export function firstUnseenCatch(log: RunLog): Moment | null {
  const e = log.events.find((e) => e.type === "safety_check" && e.unseen.length > 0);
  return e && e.type === "safety_check" ? { t: e.t, aisle: e.aisle, agent: e.unseen[0], vehicle: e.truck } : null;
}

// The anomaly detector's first flag at or after a time.
export function firstFlag(log: RunLog, afterMs = 0): Moment | null {
  const e = log.events.find((e) => e.type === "flag" && e.t >= afterMs);
  return e && e.type === "flag" ? { t: e.t, sku: e.sku, location: e.location, hint: e.hint } : null;
}

export function firstDown(log: RunLog): Moment | null {
  const e = log.events.find((e) => e.type === "vehicle" && e.state === "down");
  return e && e.type === "vehicle" ? { t: e.t, vehicle: e.vehicle } : null;
}

// A box around an aisle's nodes, in world metres, with a margin.
export function aisleFocus(layout: LogLayout, aisle: string, marginM = 6): Focus | null {
  const a = layout.aisles.find((x) => x.id === aisle);
  if (!a) return null;
  const ids = new Set([a.entry, a.exit, ...a.slots]);
  const nodes = layout.nodes.filter((n) => ids.has(n.id));
  const xs = nodes.map((n) => n.x);
  const ys = nodes.map((n) => n.y);
  return {
    x0: Math.min(...xs) - marginM,
    y0: Math.min(...ys) - marginM,
    x1: Math.max(...xs) + marginM,
    y1: Math.max(...ys) + marginM,
  };
}

// The latest callout due at a time, or null before the first.
export function calloutAt(
  callouts: Callout[],
  tMs: number,
  momentMs: number,
  moment: Moment = { t: momentMs },
): Callout | null {
  const timed = callouts.flatMap((c) => {
    const at = c.at ? c.at(moment) : momentMs + c.from;
    return at === null ? [] : [{ c, at }];
  });
  let shown: Callout | null = null;
  for (const { c, at } of timed.sort((a, b) => a.at - b.at)) if (at <= tMs) shown = c;
  return shown;
}
