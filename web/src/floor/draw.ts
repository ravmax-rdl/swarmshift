// Top-down floor drawing in PixiJS: aisles as lanes, slots as ticks, people as circles,
// vehicles as rectangles facing along their leg. Docks are notches in the front wall,
// staging lanes pads, the parking area a bay, and bulk reserve locations rack blocks.
import { Application, Container, Graphics } from "pixi.js";
import type { LogLayout } from "../log/types";
import type { AgentKind, AgentState, GateState, Point } from "../replay/timeline";

export const COLORS = {
  background: 0x0b0b0b,
  corridor: 0x161616,
  rack: 0x262626,
  lane: 0x1b1b1b,
  tick: 0x3e3e3e,
  state: {
    moving: 0xe6e6e6,
    waiting: 0xffb020,
    picking: 0x6be0a0,
    handling: 0xc08cff,
    idle: 0x6e6e6e,
    break: 0xa8b0bc, // grey-blue: resting at the depot
    searching: 0xff6a1a, // orange: the SKU wasn't where the record said
    down: 0x8b1e1e, // dark red: a vehicle out of service
  } satisfies Record<AgentState, number>,
  gate: { open: 0x6be0a0, closed: 0xff5a4f, truck: 0xf5a623, backout: 0x8ab4ff } satisfies Record<GateState, number>,
  dock: 0x3a3a3a,
  staging: 0x202a24,
  parking: 0x2c2c2c,
  reserve: 0x30302a,
  overflow: 0x5a5030,
};

export interface Mark extends Point {
  id: string;
}

export interface FloorMarks {
  docks: Mark[];
  staging: Mark[];
  parking: Mark[];
  reserve: Mark[];
  overflow: Mark[];
}

// Where the floor's non-aisle areas sit, in world coordinates. Empty for a pick-only floor.
export function floorMarks(layout: LogLayout): FloorMarks {
  const of = (kind: string): Mark[] =>
    layout.nodes.filter((n) => n.kind === kind).map((n) => ({ id: n.id, x: n.x, y: n.y }));
  const byId = new Map(layout.nodes.map((n) => [n.id, n]));
  const overflow = (layout.overflow ?? []).flatMap((id) => {
    const n = byId.get(id);
    return n ? [{ id, x: n.x, y: n.y }] : [];
  });
  return { docks: of("dock"), staging: of("staging"), parking: of("parking"), reserve: of("reserve"), overflow };
}

export interface Fit {
  scale: number;
  toScreen(p: Point): Point;
}

// Fit the layout's nodes into width × height with padding; world y grows toward the back,
// so screen y is flipped to put the front cross-aisle at the bottom.
export function fitLayout(layout: LogLayout, width: number, height: number, pad = 24): Fit {
  const xs = layout.nodes.map((n) => n.x);
  const ys = layout.nodes.map((n) => n.y);
  const [minX, maxX, minY, maxY] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const scale = Math.min((width - 2 * pad) / Math.max(1, maxX - minX), (height - 2 * pad) / Math.max(1, maxY - minY));
  const offX = (width - (maxX - minX) * scale) / 2;
  const offY = (height - (maxY - minY) * scale) / 2;
  return { scale, toScreen: (p) => ({ x: offX + (p.x - minX) * scale, y: height - offY - (p.y - minY) * scale }) };
}

export function drawFloor(layout: LogLayout, fit: Fit): Container {
  const floor = new Container();
  const g = new Graphics();
  const node = new Map(layout.nodes.map((n) => [n.id, n]));
  const half = Math.max(2, fit.scale * 0.6);
  for (const aisle of layout.aisles) {
    const front = fit.toScreen(node.get(aisle.entry)!);
    const back = fit.toScreen(node.get(aisle.exit)!);
    const top = Math.min(front.y, back.y);
    const length = Math.abs(front.y - back.y);
    g.rect(front.x - half * 2.4, top, half * 1.2, length).fill(COLORS.rack);
    g.rect(front.x + half * 1.2, top, half * 1.2, length).fill(COLORS.rack);
    g.rect(front.x - half, top, half * 2, length).fill(COLORS.lane);
    for (const slot of aisle.slots) {
      const s = fit.toScreen(node.get(slot)!);
      g.moveTo(s.x - half, s.y).lineTo(s.x + half, s.y).stroke({ width: 1, color: COLORS.tick });
    }
  }
  for (const n of layout.nodes) {
    if (n.kind === "corridor" || n.kind === "depot") {
      const p = fit.toScreen(n);
      g.circle(p.x, p.y, Math.max(2, fit.scale * 0.4)).fill(COLORS.corridor);
    }
  }
  const marks = floorMarks(layout);
  const unit = Math.max(3, fit.scale);
  for (const m of marks.docks) {
    const p = fit.toScreen(m);
    g.rect(p.x - unit, p.y - unit * 0.4, unit * 2, unit * 0.8).fill(COLORS.dock);
  }
  for (const m of marks.staging) {
    const p = fit.toScreen(m);
    g.rect(p.x - unit * 0.9, p.y - unit * 0.9, unit * 1.8, unit * 1.8).fill(COLORS.staging);
  }
  for (const m of marks.parking) {
    const p = fit.toScreen(m);
    g.rect(p.x - unit * 1.4, p.y - unit, unit * 2.8, unit * 2).stroke({ width: 1, color: COLORS.parking });
  }
  for (const m of marks.reserve) {
    const p = fit.toScreen(m);
    g.rect(p.x - unit * 0.8, p.y - unit * 0.45, unit * 1.6, unit * 0.9).fill(COLORS.reserve);
  }
  for (const m of marks.overflow) {
    const p = fit.toScreen(m);
    g.rect(p.x - half * 2.4, p.y - half * 0.5, half * 1.2, half).fill(COLORS.overflow);
  }
  floor.addChild(g);
  return floor;
}

// People are circles; a reach truck is a long rectangle (it holds two lane slots), a
// forklift a shorter one. Both point along +x until rotated to their heading.
function agentShape(kind: AgentKind, radius: number): Graphics {
  if (kind === "picker") return new Graphics().circle(0, 0, radius).fill(0xffffff);
  const length = kind === "reach_truck" ? radius * 3.2 : radius * 2.4;
  return new Graphics()
    .rect(-length / 2, -radius * 0.8, length, radius * 1.6)
    .fill(0xffffff)
    .rect(length / 2 - radius * 0.5, -radius * 0.8, radius * 0.5, radius * 1.6)
    .fill(0x000000); // the forks, at the front
}

export class AgentLayer {
  readonly container = new Container();
  private readonly shapes = new Map<string, Graphics>();

  constructor(agents: { id: string; kind: AgentKind }[], radius: number) {
    for (const { id, kind } of agents) {
      const shape = agentShape(kind, radius);
      this.shapes.set(id, shape);
      this.container.addChild(shape);
    }
  }

  // `heading` is in world radians; the screen's y is flipped, so it turns the other way.
  update(id: string, at: Point, state: AgentState, heading = 0, visible = true): void {
    const shape = this.shapes.get(id);
    if (!shape) return;
    shape.visible = visible;
    shape.position.set(at.x, at.y);
    shape.rotation = -heading;
    shape.tint = COLORS.state[state];
  }
}

// A bar across each aisle's lane at its entry, coloured by the aisle's gate.
export class GateLayer {
  readonly container = new Container();
  private readonly bars = new Map<string, Graphics>();

  constructor(layout: LogLayout, fit: Fit) {
    const node = new Map(layout.nodes.map((n) => [n.id, n]));
    const half = Math.max(2, fit.scale * 0.6);
    for (const aisle of layout.aisles) {
      const at = fit.toScreen(node.get(aisle.entry)!);
      const bar = new Graphics().rect(-half, -1.5, half * 2, 3).fill(0xffffff);
      bar.position.set(at.x, at.y);
      bar.tint = COLORS.gate.open;
      this.bars.set(aisle.id, bar);
      this.container.addChild(bar);
    }
  }

  set(aisle: string, state: GateState): void {
    const bar = this.bars.get(aisle);
    if (bar) bar.tint = COLORS.gate[state];
  }
}

export async function createApp(host: HTMLElement): Promise<Application> {
  const app = new Application();
  await app.init({ resizeTo: host, background: COLORS.background, antialias: true });
  host.appendChild(app.canvas);
  return app;
}
