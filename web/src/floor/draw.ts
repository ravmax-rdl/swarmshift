// Top-down floor drawing in PixiJS: aisles as lanes, slots as ticks, people as circles,
// vehicles as rectangles facing along their leg. Docks are notches in the front wall,
// staging lanes pads, the parking area a bay, and bulk reserve locations rack blocks.
// Over that: lanes tinted by how many people are in them against the cap, waiting tasks as
// markers, trucks at the docks, and the slots an overflow pallet was just put in.
import { Application, Circle, Container, Graphics, Text } from "pixi.js";
import type { FlagEvent, LogLayout, PlaceEvent } from "../log/types";
import type { OccupancyLevel, TaskInfo, Truck } from "../replay/floorstate";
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
  // Lane tints: nobody in the aisle, fewer than the cap, at it, over it.
  occupancy: { empty: 0x1b1b1b, below: 0x1a2b22, at: 0x6a4a0c, above: 0x7a231f } satisfies Record<OccupancyLevel, number>,
  task: {
    pick: 0xe6e6e6,
    replenish: 0xc08cff,
    putaway: 0xc08cff,
    unload: 0x8ab4ff,
    load: 0x8ab4ff,
    count: 0x6be0a0,
  } satisfies Record<TaskInfo["cls"], number>,
  truck: { inbound: 0x8ab4ff, outbound: 0xc08cff } satisfies Record<Truck["kind"], number>,
  place: { nearest: 0x6e6e6e, larder: 0x6be0a0, scatter: 0xffb020 } satisfies Record<PlaceEvent["rule"], number>,
  flag: 0xe24d8b, // a face the anomaly detector flagged
  label: 0xa3a3a3,
  selected: 0xffffff,
};

export function occupancyTint(level: OccupancyLevel): number {
  return COLORS.occupancy[level];
}

export interface TaskMarker extends Point {
  node: string;
  tasks: TaskInfo[];
}

// One marker per node with waiting tasks, in order of each node's oldest task; pick lists,
// which start nowhere in particular, are one marker at the depot.
export function markerPositions(tasks: TaskInfo[], layout: LogLayout): TaskMarker[] {
  const nodes = new Map(layout.nodes.map((n) => [n.id, n]));
  const depot = layout.nodes.find((n) => n.kind === "depot");
  const marks = new Map<string, TaskMarker>();
  for (const task of tasks) {
    const node = task.node !== null ? nodes.get(task.node) : depot;
    if (!node) continue;
    const mark = marks.get(node.id) ?? { node: node.id, x: node.x, y: node.y, tasks: [] };
    mark.tasks.push(task);
    marks.set(node.id, mark);
  }
  return [...marks.values()];
}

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

// Something dragged onto the floor to branch the run: a waiting task or a vehicle.
export interface DragItem {
  kind: "task" | "vehicle";
  id: string;
}

// The item nearest a point within a distance, or null: where a dragged task or vehicle lands.
export function nearest<T extends Point>(items: T[], at: Point, within: number): T | null {
  let best: T | null = null;
  let bestDistance = within;
  for (const item of items) {
    const d = Math.hypot(item.x - at.x, item.y - at.y);
    if (d <= bestDistance) {
      best = item;
      bestDistance = d;
    }
  }
  return best;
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
  private readonly ring: Graphics;
  private selected: string | null = null;

  // `onSelect` is called with an agent's id when it is clicked.
  constructor(agents: { id: string; kind: AgentKind }[], radius: number, onSelect?: (id: string) => void) {
    for (const { id, kind } of agents) {
      const shape = agentShape(kind, radius);
      if (onSelect) {
        shape.eventMode = "static";
        shape.cursor = "pointer";
        shape.hitArea = new Circle(0, 0, Math.max(10, radius * 2));
        shape.on("pointertap", () => onSelect(id));
      }
      this.shapes.set(id, shape);
      this.container.addChild(shape);
    }
    this.ring = new Graphics().circle(0, 0, radius * 2.2).stroke({ width: 1.5, color: COLORS.selected });
    this.ring.visible = false;
    this.container.addChild(this.ring);
  }

  select(id: string | null): void {
    this.selected = id;
  }

  // `heading` is in world radians; the screen's y is flipped, so it turns the other way.
  update(id: string, at: Point, state: AgentState, heading = 0, visible = true): void {
    const shape = this.shapes.get(id);
    if (!shape) return;
    shape.visible = visible;
    shape.position.set(at.x, at.y);
    shape.rotation = -heading;
    shape.tint = COLORS.state[state];
    if (id === this.selected) {
      this.ring.visible = true;
      this.ring.position.set(at.x, at.y);
    } else if (this.selected === null) {
      this.ring.visible = false;
    }
  }
}

// Each aisle's lane, tinted by how many people are in it against the cap. An empty aisle
// shows the plain lane underneath.
export class AisleLayer {
  readonly container = new Container();
  private readonly lanes = new Map<string, Graphics>();

  constructor(layout: LogLayout, fit: Fit) {
    const node = new Map(layout.nodes.map((n) => [n.id, n]));
    const half = Math.max(2, fit.scale * 0.6);
    for (const aisle of layout.aisles) {
      const front = fit.toScreen(node.get(aisle.entry)!);
      const back = fit.toScreen(node.get(aisle.exit)!);
      const lane = new Graphics().rect(-half, 0, half * 2, Math.abs(front.y - back.y)).fill(0xffffff);
      lane.position.set(front.x, Math.min(front.y, back.y));
      lane.alpha = 0;
      this.lanes.set(aisle.id, lane);
      this.container.addChild(lane);
    }
  }

  set(aisle: string, level: OccupancyLevel): void {
    const lane = this.lanes.get(aisle);
    if (!lane) return;
    lane.tint = occupancyTint(level);
    lane.alpha = level === "empty" ? 0 : 0.85;
  }
}

// Waiting tasks as diamonds on the rack beside their node, coloured by class; the depot's
// marker carries the number of pick lists waiting.
export class MarkerLayer {
  readonly container = new Container();
  private readonly g = new Graphics();
  private readonly depotLabel = new Text({ text: "", style: { fontFamily: "monospace", fontSize: 10, fill: COLORS.label } });

  constructor(
    private readonly layout: LogLayout,
    private readonly fit: Fit,
  ) {
    this.container.addChild(this.g, this.depotLabel);
  }

  update(tasks: TaskInfo[]): void {
    const size = Math.max(3.5, this.fit.scale * 0.4);
    const side = Math.max(2, this.fit.scale * 0.6) * 1.8;
    this.g.clear();
    this.depotLabel.visible = false;
    for (const mark of markerPositions(tasks, this.layout)) {
      const p = this.fit.toScreen(mark);
      const isDepot = mark.tasks[0]!.node === null;
      const x = isDepot ? p.x + size * 3 : p.x - side;
      const y = p.y;
      this.g
        .poly([x, y - size, x + size, y, x, y + size, x - size, y])
        .fill(COLORS.task[mark.tasks[0]!.cls])
        .stroke({ width: 1, color: COLORS.background });
      if (mark.tasks.length > 1 && !isDepot) {
        this.g.circle(x, y - size * 1.8, size * 0.35).fill(COLORS.task[mark.tasks[0]!.cls]);
      }
      if (isDepot) {
        this.depotLabel.text = `${mark.tasks.length} ${mark.tasks.length === 1 ? "list" : "lists"} waiting`;
        this.depotLabel.position.set(x + size * 2, y - 6);
        this.depotLabel.visible = true;
      }
    }
  }
}

// Trucks at the docks: a trailer over the dock's notch, with its departure time (outbound)
// or its pallets (inbound) beside it.
export class TruckLayer {
  readonly container = new Container();
  private readonly g = new Graphics();
  private readonly labels = new Map<string, Text>();

  constructor(
    private readonly layout: LogLayout,
    private readonly fit: Fit,
    private readonly clockText: (tMs: number) => string,
  ) {
    this.container.addChild(this.g);
  }

  update(trucks: Truck[]): void {
    const nodes = new Map(this.layout.nodes.map((n) => [n.id, n]));
    // Alternate docks' labels sit a row lower, so neighbours' labels don't run together.
    const row = new Map(
      this.layout.nodes
        .filter((n) => n.kind === "dock")
        .sort((a, b) => a.x - b.x)
        .map((n, i) => [n.id, i % 2]),
    );
    const unit = Math.max(3, this.fit.scale);
    this.g.clear();
    for (const label of this.labels.values()) label.visible = false;
    for (const truck of trucks) {
      const node = nodes.get(truck.dock);
      if (!node) continue;
      const p = this.fit.toScreen(node);
      const color = COLORS.truck[truck.kind];
      this.g.rect(p.x - unit * 0.8, p.y - unit * 0.1, unit * 1.6, unit * 1.4).fill({ color, alpha: 0.25 }).stroke({ width: 1, color });
      let label = this.labels.get(truck.dock);
      if (!label) {
        label = new Text({ text: "", style: { fontFamily: "monospace", fontSize: 9, fill: COLORS.label } });
        this.labels.set(truck.dock, label);
        this.container.addChild(label);
      }
      // Short enough to sit under neighbouring docks: "in 20" pallets, "out 10:00".
      label.text =
        truck.kind === "inbound" ? `in ${truck.pallets ?? "?"}` : `out ${truck.departs !== null ? this.clockText(truck.departs).slice(0, 5) : "?"}`;
      label.anchor.set(0.5, 0);
      label.position.set(p.x, p.y + unit * 1.45 + (row.get(truck.dock) ?? 0) * 10);
      label.visible = true;
    }
  }
}

// Slots an overflow pallet was just put in, outlined in the colour of the placer's rule.
export class PlaceLayer {
  readonly container = new Container();
  private readonly g = new Graphics();

  constructor(
    private readonly layout: LogLayout,
    private readonly fit: Fit,
  ) {
    this.container.addChild(this.g);
  }

  update(places: PlaceEvent[]): void {
    const nodes = new Map(this.layout.nodes.map((n) => [n.id, n]));
    const r = Math.max(3, this.fit.scale * 0.55);
    this.g.clear();
    for (const place of places) {
      for (const slot of place.slots) {
        const node = nodes.get(slot);
        if (!node) continue;
        const p = this.fit.toScreen(node);
        this.g.rect(p.x - r, p.y - r, r * 2, r * 2).stroke({ width: 1.5, color: COLORS.place[place.rule] });
      }
    }
  }
}

// The slots of the faces flagged scans name ("A03.s07.R2" is slot "A03.s07"), each once.
export function flagSlots(flags: FlagEvent[]): string[] {
  return [...new Set(flags.map((f) => f.location.slice(0, f.location.lastIndexOf("."))))];
}

// Faces the anomaly detector flagged in the last few minutes, ringed at their slot.
export class FlagLayer {
  readonly container = new Container();
  private readonly g = new Graphics();

  constructor(
    private readonly layout: LogLayout,
    private readonly fit: Fit,
  ) {
    this.container.addChild(this.g);
  }

  update(flags: FlagEvent[]): void {
    const nodes = new Map(this.layout.nodes.map((n) => [n.id, n]));
    const r = Math.max(4, this.fit.scale * 0.8);
    this.g.clear();
    for (const slot of flagSlots(flags)) {
      const node = nodes.get(slot);
      if (!node) continue;
      const p = this.fit.toScreen(node);
      this.g.circle(p.x, p.y, r).stroke({ width: 2, color: COLORS.flag });
    }
  }
}

// A box on the floor, in world metres, for the camera to frame.
export interface Focus {
  x0: number;
  y0: number;
  x1: number;
  y1: number;
}

// Moves a container so a box of the floor fills the view, easing toward it each frame.
export class Camera {
  private target = { scale: 1, x: 0, y: 0 };

  constructor(
    private readonly world: Container,
    private readonly fit: Fit,
    private readonly width: number,
    private readonly height: number,
  ) {}

  frame(focus: Focus | null, snap = false): void {
    if (!focus) {
      this.target = { scale: 1, x: 0, y: 0 };
    } else {
      const a = this.fit.toScreen({ x: focus.x0, y: focus.y0 });
      const b = this.fit.toScreen({ x: focus.x1, y: focus.y1 });
      const w = Math.max(20, Math.abs(b.x - a.x));
      const h = Math.max(20, Math.abs(b.y - a.y));
      const scale = Math.min(4, 0.85 * Math.min(this.width / w, this.height / h));
      const cx = (a.x + b.x) / 2;
      const cy = (a.y + b.y) / 2;
      this.target = { scale, x: this.width / 2 - cx * scale, y: this.height / 2 - cy * scale };
    }
    if (snap) this.apply(1);
  }

  // Ease a share of the way to the target.
  apply(share = 0.12): void {
    const w = this.world;
    const s = w.scale.x + (this.target.scale - w.scale.x) * share;
    w.scale.set(s);
    w.position.set(w.position.x + (this.target.x - w.position.x) * share, w.position.y + (this.target.y - w.position.y) * share);
  }

  // A screen point (in the canvas) back in the floor's unscaled screen coordinates.
  unproject(x: number, y: number): Point {
    return { x: (x - this.world.position.x) / this.world.scale.x, y: (y - this.world.position.y) / this.world.scale.y };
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
