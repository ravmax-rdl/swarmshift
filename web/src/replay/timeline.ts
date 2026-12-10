// Replay index: where each agent is, and what it is doing, at any time in a log.
// Move legs run at constant speed along their path; between legs an agent stays put.
// Vehicles are agents of their own; a person riding one is where the vehicle is.
// A person on break, or searching a wrong location, and a vehicle that is down, each have a
// state of their own; so does a wait the simulation counts as blocked (KPI 2). People
// absent all shift are flagged so the floor can leave them out.
import type {
  AgentInfo,
  GateEvent,
  HandleEvent,
  MoveEvent,
  PickEvent,
  RunLog,
  VehicleEvent,
  WaitEvent,
} from "../log/types";

export type AgentState =
  | "moving"
  | "blocked"
  | "waiting"
  | "picking"
  | "handling"
  | "idle"
  | "break"
  | "searching"
  | "down";

// The waits the simulation counts as blocked in aisles (BLOCKED_REASONS in sim/world.py;
// tests/test_viewer_constants.py keeps the two in step). Any other wait is for work, a
// vehicle or a break.
export const BLOCKED_REASONS: readonly WaitEvent["reason"][] = ["slot", "entry", "truck", "gate"];
export type AgentKind = AgentInfo["kind"];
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
  kindOf(agent: string): AgentKind;
  // The vehicle a person is riding at a time, or null (always null for a vehicle).
  ridingAt(agent: string, tMs: number): string | null;
  // Direction of travel in world coordinates (radians from +x): along the current leg, or
  // the last one when stopped; 0 before the first.
  headingAt(agent: string, tMs: number): number;
  // An aisle's gate at a time. Open before its first gate event, and in logs without any.
  gateAt(aisle: string, tMs: number): GateState;
  // Absent all shift (logs before 1.4.0 have no absences).
  absent(agent: string): boolean;
  // The last node an agent reached: on a leg, the last one it passed; before any, its start.
  nodeAt(agent: string, tMs: number): string;
}

interface Leg {
  t: number;
  t1: number;
  path: string[];
  points: Point[];
  cumulative: number[]; // distance from the leg start to each point
}

interface Span {
  t: number;
  t1: number;
}

interface Ride extends Span {
  vehicle: string;
}

interface Wait extends Span {
  reason: WaitEvent["reason"];
}

interface Pick extends Span {
  search: boolean; // at a wrong location: the picker is searching for the SKU
}

interface Track {
  kind: AgentKind;
  startNode: string;
  start: Point;
  legs: Leg[];
  waits: Wait[];
  picks: Pick[];
  handles: Span[];
  rides: Ride[];
  downs: Span[]; // a vehicle out of service, from down to up
  absent: boolean;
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

// The span under way at a time, or null.
function spanAt<T extends Span>(spans: T[], t: number): T | null {
  const i = lastStartingBy(spans, t);
  return i >= 0 && t <= spans[i]!.t1 ? spans[i]! : null;
}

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

// Index of the last point on a leg passed by a time (the first point if none yet).
function reachedIndex(leg: Leg, tMs: number): number {
  const total = leg.cumulative[leg.cumulative.length - 1]!;
  const share = leg.t1 > leg.t ? Math.min(1, Math.max(0, (tMs - leg.t) / (leg.t1 - leg.t))) : 1;
  const distance = share * total;
  let reached = 0;
  for (let i = 1; i < leg.points.length && leg.cumulative[i]! <= distance; i++) reached = i;
  return reached;
}

// Direction of the segment the leg is on at a time (the last segment with length at its end).
function headingAlong(leg: Leg, tMs: number): number {
  const total = leg.cumulative[leg.cumulative.length - 1]!;
  const share = leg.t1 > leg.t ? Math.min(1, Math.max(0, (tMs - leg.t) / (leg.t1 - leg.t))) : 1;
  const distance = share * total;
  let heading = 0;
  for (let i = 1; i < leg.points.length; i++) {
    const from = leg.points[i - 1]!;
    const to = leg.points[i]!;
    if (to.x !== from.x || to.y !== from.y) heading = Math.atan2(to.y - from.y, to.x - from.x);
    if (distance < leg.cumulative[i]!) break;
  }
  return heading;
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
    tracks.set(a.id, {
      kind: a.kind,
      startNode: a.start_node,
      start: node(a.start_node),
      legs: [],
      waits: [],
      picks: [],
      handles: [],
      rides: [],
      downs: [],
      absent: a.absent === true,
    });
  }
  const openRides = new Map<string, Ride>(); // vehicle id -> the ride under way
  for (const e of log.events) {
    if (e.type === "move") {
      const move = e as MoveEvent;
      const points = move.path.map(node);
      const cumulative = [0];
      for (let i = 1; i < points.length; i++) {
        cumulative.push(cumulative[i - 1]! + Math.hypot(points[i]!.x - points[i - 1]!.x, points[i]!.y - points[i - 1]!.y));
      }
      tracks.get(move.agent)?.legs.push({ t: move.t, t1: move.t1, path: move.path, points, cumulative });
    } else if (e.type === "wait") {
      const wait = e as WaitEvent;
      tracks.get(wait.agent)?.waits.push({ t: wait.t, t1: wait.t1, reason: wait.reason });
    } else if (e.type === "pick") {
      const pick = e as PickEvent;
      tracks.get(pick.agent)?.picks.push({ t: pick.t, t1: pick.t1, search: pick.wrong_location === true });
    } else if (e.type === "handle") {
      const handle = e as HandleEvent;
      tracks.get(handle.agent)?.handles.push({ t: handle.t, t1: handle.t1 });
    } else if (e.type === "vehicle") {
      const v = e as VehicleEvent;
      if (v.state === "taken" && v.driver) {
        const ride: Ride = { t: v.t, t1: Infinity, vehicle: v.vehicle };
        tracks.get(v.driver)?.rides.push(ride);
        openRides.set(v.vehicle, ride);
      } else if (v.state === "parked") {
        const ride = openRides.get(v.vehicle);
        if (ride) ride.t1 = v.t;
        openRides.delete(v.vehicle);
      } else if (v.state === "down") {
        tracks.get(v.vehicle)?.downs.push({ t: v.t, t1: Infinity });
      } else if (v.state === "up") {
        const downs = tracks.get(v.vehicle)?.downs ?? [];
        const last = downs[downs.length - 1];
        if (last && last.t1 === Infinity) last.t1 = v.t;
      }
    } else if (e.type === "gate") {
      const gate = e as GateEvent;
      const list = gates.get(gate.aisle) ?? [];
      list.push({ t: gate.t, state: gate.state });
      gates.set(gate.aisle, list);
    }
  }
  for (const list of gates.values()) list.sort((a, b) => a.t - b.t);
  for (const track of tracks.values()) {
    for (const list of [track.legs, track.waits, track.picks, track.handles, track.rides, track.downs]) {
      list.sort((a, b) => a.t - b.t);
    }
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
      if (spanAt(track.downs, tMs)) return "down";
      const i = lastStartingBy(track.legs, tMs);
      if (i >= 0 && tMs < track.legs[i]!.t1) return "moving";
      const wait = spanAt(track.waits, tMs);
      if (wait) {
        if (wait.reason === "break") return "break";
        if (BLOCKED_REASONS.includes(wait.reason)) return "blocked";
        return wait.reason === "radio" ? "idle" : "waiting"; // radioing in a finished task
      }
      const pick = spanAt(track.picks, tMs);
      if (pick) return pick.search ? "searching" : "picking";
      if (spanAt(track.handles, tMs)) return "handling";
      return "idle";
    },
    kindOf(agent) {
      return trackOf(agent).kind;
    },
    ridingAt(agent, tMs) {
      const rides = trackOf(agent).rides;
      const i = lastStartingBy(rides, tMs);
      return i >= 0 && tMs < rides[i]!.t1 ? rides[i]!.vehicle : null;
    },
    headingAt(agent, tMs) {
      const track = trackOf(agent);
      const i = lastStartingBy(track.legs, tMs);
      if (i < 0) return 0;
      return headingAlong(track.legs[i]!, Math.min(tMs, track.legs[i]!.t1));
    },
    gateAt(aisle, tMs) {
      const list = gates.get(aisle);
      const i = list ? lastStartingBy(list, tMs) : -1;
      return i < 0 ? "open" : list![i]!.state;
    },
    absent(agent) {
      return trackOf(agent).absent;
    },
    nodeAt(agent, tMs) {
      const track = trackOf(agent);
      const i = lastStartingBy(track.legs, tMs);
      if (i < 0) return track.startNode;
      const leg = track.legs[i]!;
      if (tMs >= leg.t1) return leg.path[leg.path.length - 1]!;
      return leg.path[reachedIndex(leg, tMs)]!;
    },
  };
}
