// Replay index: where each agent is, and what it is doing, at any time in a log.
// Move legs run at constant speed along their path; between legs an agent stays put.
import type { GateEvent, MoveEvent, PickEvent, RunLog, WaitEvent } from "../log/types";

export type AgentState = "moving" | "waiting" | "picking" | "idle";
export type GateState = GateEvent["state"];
export interface Point {
  x: number;
  y: number;
}

export interface Timeline {
  durationMs: number;
  agents: string[];
  positionAt(agent: string, tMs: number): Point;
  stateAt(agent: string, tMs: number): AgentState;
  // An aisle's gate at a time. Open before its first gate event, and in logs without any.
  gateAt(aisle: string, tMs: number): GateState;
}

interface Leg {
  t: number;
  t1: number;
  points: Point[];
  cumulative: number[]; // distance from the leg start to each point
}

interface Span {
  t: number;
  t1: number;
}

interface Track {
  start: Point;
  legs: Leg[];
  waits: Span[];
  picks: Span[];
}

// Index of the last item whose start time is <= t, or -1.
function lastStartingBy<T extends { t: number }>(items: T[], t: number): number {
  let lo = 0;
  let hi = items.length - 1;
  let found = -1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (items[mid]!.t <= t) {
      found = mid;
      lo = mid + 1;
    } else {
      hi = mid - 1;
    }
  }
  return found;
}

const inside = (spans: Span[], t: number): boolean => {
  const i = lastStartingBy(spans, t);
  return i >= 0 && t <= spans[i]!.t1;
};

function pointAlong(leg: Leg, tMs: number): Point {
  const total = leg.cumulative[leg.cumulative.length - 1]!;
  const share = leg.t1 > leg.t ? Math.min(1, Math.max(0, (tMs - leg.t) / (leg.t1 - leg.t))) : 1;
  const distance = share * total;
  for (let i = 1; i < leg.points.length; i++) {
    if (distance <= leg.cumulative[i]! || i === leg.points.length - 1) {
      const from = leg.points[i - 1]!;
      const to = leg.points[i]!;
      const span = leg.cumulative[i]! - leg.cumulative[i - 1]!;
      const f = span > 0 ? (distance - leg.cumulative[i - 1]!) / span : 1;
      return { x: from.x + (to.x - from.x) * f, y: from.y + (to.y - from.y) * f };
    }
  }
  return leg.points[leg.points.length - 1]!;
}

export function buildTimeline(log: RunLog): Timeline {
  const nodes = new Map(log.header.layout.nodes.map((n) => [n.id, { x: n.x, y: n.y }]));
  const node = (id: string): Point => {
    const p = nodes.get(id);
    if (!p) throw new Error(`log references unknown node ${id}`);
    return p;
  };
  const tracks = new Map<string, Track>();
  const gates = new Map<string, { t: number; state: GateState }[]>();
  for (const a of log.header.agents) {
    tracks.set(a.id, { start: node(a.start_node), legs: [], waits: [], picks: [] });
  }
  for (const e of log.events) {
    if (e.type === "move") {
      const move = e as MoveEvent;
      const points = move.path.map(node);
      const cumulative = [0];
      for (let i = 1; i < points.length; i++) {
        cumulative.push(cumulative[i - 1]! + Math.hypot(points[i]!.x - points[i - 1]!.x, points[i]!.y - points[i - 1]!.y));
      }
      tracks.get(move.agent)?.legs.push({ t: move.t, t1: move.t1, points, cumulative });
    } else if (e.type === "wait") {
      const wait = e as WaitEvent;
      tracks.get(wait.agent)?.waits.push({ t: wait.t, t1: wait.t1 });
    } else if (e.type === "pick") {
      const pick = e as PickEvent;
      tracks.get(pick.agent)?.picks.push({ t: pick.t, t1: pick.t1 });
    } else if (e.type === "gate") {
      const gate = e as GateEvent;
      const list = gates.get(gate.aisle) ?? [];
      list.push({ t: gate.t, state: gate.state });
      gates.set(gate.aisle, list);
    }
  }
  for (const list of gates.values()) list.sort((a, b) => a.t - b.t);
  for (const track of tracks.values()) {
    for (const list of [track.legs, track.waits, track.picks]) list.sort((a, b) => a.t - b.t);
  }
  const trackOf = (agent: string): Track => {
    const track = tracks.get(agent);
    if (!track) throw new Error(`unknown agent ${agent}`);
    return track;
  };

  return {
    durationMs: log.header.shift_ms,
    agents: [...tracks.keys()],
    positionAt(agent, tMs) {
      const track = trackOf(agent);
      const i = lastStartingBy(track.legs, tMs);
      if (i < 0) return track.start;
      const leg = track.legs[i]!;
      return tMs <= leg.t1 ? pointAlong(leg, tMs) : leg.points[leg.points.length - 1]!;
    },
    stateAt(agent, tMs) {
      const track = trackOf(agent);
      const i = lastStartingBy(track.legs, tMs);
      if (i >= 0 && tMs < track.legs[i]!.t1) return "moving";
      if (inside(track.waits, tMs)) return "waiting";
      if (inside(track.picks, tMs)) return "picking";
      return "idle";
    },
    gateAt(aisle, tMs) {
      const list = gates.get(aisle);
      const i = list ? lastStartingBy(list, tMs) : -1;
      return i < 0 ? "open" : list![i]!.state;
    },
  };
}
