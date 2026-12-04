// Top-down floor drawing in PixiJS: aisles as lanes, slots as ticks, agents as circles.
import { Application, Container, Graphics } from "pixi.js";
import type { LogLayout } from "../log/types";
import type { AgentState, GateState, Point } from "../replay/timeline";

export const COLORS = {
  background: 0x0b0b0b,
  corridor: 0x161616,
  rack: 0x262626,
  lane: 0x1b1b1b,
  tick: 0x3e3e3e,
  state: { moving: 0xe6e6e6, waiting: 0xffb020, picking: 0x6be0a0, idle: 0x6e6e6e } satisfies Record<AgentState, number>,
  gate: { open: 0x6be0a0, closed: 0xff5a4f, truck: 0xf5a623, backout: 0x8ab4ff } satisfies Record<GateState, number>,
};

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
  floor.addChild(g);
  return floor;
}

export class AgentLayer {
  readonly container = new Container();
  private readonly dots = new Map<string, Graphics>();

  constructor(agents: string[], private readonly radius: number) {
    for (const id of agents) {
      const dot = new Graphics().circle(0, 0, radius).fill(0xffffff);
      this.dots.set(id, dot);
      this.container.addChild(dot);
    }
  }

  update(id: string, at: Point, state: AgentState): void {
    const dot = this.dots.get(id);
    if (!dot) return;
    dot.position.set(at.x, at.y);
    dot.tint = COLORS.state[state];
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
