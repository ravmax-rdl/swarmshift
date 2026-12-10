// Top-down floor drawing in PixiJS, in the Figma file's map language (Components → Map tile,
// Agent marker): racks as grey blocks with shelf lines, aisles as lanes between them, people
// as discs knocked out of the floor, vehicles as rounded squares with a heading notch.
// Over that: lanes tinted by congestion, a gated aisle in orange, waiting tasks as markers,
// trucks at the docks, and the slots an overflow pallet was just put in. Every colour is a
// design token, so the floor follows the light and dark themes.
import { Application, Circle, Container, Graphics, Text } from "pixi.js";
import { type Theme, tokenColor } from "../design/tokens";
import type { FlagEvent, LogLayout, PlaceEvent } from "../log/types";
import type { TaskInfo, Truck } from "../replay/floorstate";
import type { AgentKind, AgentState, GateState, Point } from "../replay/timeline";

export interface AgentLook {
  color: number;
  hollow: boolean; // a ring rather than a disc
}

export interface Palette {
  background: number;
  rack: number;
  shelf: number;
  lane: number;
  laneEdge: number;
  corridor: number;
  label: number;
  knockout: number; // the floor-coloured ring that lifts a marker off the map
  agent: Record<AgentState, AgentLook>;
  heat: [number, number, number, number];
  gated: { fill: number; edge: number };
  held: { fill: number; edge: number }; // a truck holds the aisle
  dock: { fill: number; edge: number; bar: number };
  staging: number;
  parking: number;
  reserve: number;
  overflow: number;
  task: number;
  truck: Record<Truck["kind"], number>;
  place: Record<PlaceEvent["rule"], number>;
  flag: number;
  selected: number;
}

// The floor's colours in a theme. Agent statuses follow Figma's Agent status set: grey idle,
// solid travelling, orange picking, an orange ring waiting, red blocked; Swarmshift's own
// states add searching (amber, at a wrong location), on break (a grey ring) and a vehicle
// down (a red ring).
export function floorPalette(theme: Theme): Palette {
  const c = (token: Parameters<typeof tokenColor>[0]) => tokenColor(token, theme);
  const solid = (color: number): AgentLook => ({ color, hollow: false });
  const ring = (color: number): AgentLook => ({ color, hollow: true });
  return {
    background: c("bg-subtle"),
    rack: c("viz-rack"),
    shelf: c("bg-default"),
    lane: c("bg-subtle"),
    laneEdge: c("viz-grid"),
    corridor: c("viz-grid"),
    label: c("text-tertiary"),
    knockout: c("bg-default"),
    agent: {
      idle: solid(c("viz-agent-idle")),
      moving: solid(c("viz-agent")),
      picking: solid(c("accent-default")),
      handling: solid(c("accent-default")),
      waiting: ring(c("accent-default")),
      blocked: solid(c("danger-default")),
      searching: solid(c("warn-default")),
      break: ring(c("border-strong")),
      down: ring(c("danger-default")),
    },
    heat: [c("viz-heat-1"), c("viz-heat-2"), c("viz-heat-3"), c("viz-heat-4")],
    gated: { fill: c("accent-subtle"), edge: c("accent-default") },
    held: { fill: c("warn-subtle"), edge: c("viz-gate-truck") },
    dock: { fill: c("bg-muted"), edge: c("border-strong"), bar: c("text-primary") },
    staging: c("bg-muted"),
    parking: c("border-strong"),
    reserve: c("viz-rack"),
    overflow: c("border-strong"),
    task: c("text-secondary"),
    truck: { inbound: c("info-default"), outbound: c("text-primary") },
    place: { larder: c("accent-default"), scatter: c("warn-default"), nearest: c("text-tertiary") },
    flag: c("danger-default"),
    selected: c("accent-default"),
  };
}

// How congested an aisle is, as a step of the heat ramp: 0 empty, 1 to 4 from one person to
// over the cap (3 is at it).
export function congestion(count: number, kStar: number): 0 | 1 | 2 | 3 | 4 {
  if (count <= 0) return 0;
  if (count > kStar) return 4;
  if (count === kStar) return 3;
  return count >= kStar / 2 ? 2 : 1;
}

// The heat view's step for the share of the shift an aisle spent at or over the cap.
export function heatStep(share: number): 0 | 1 | 2 | 3 | 4 {
  if (share <= 0) return 0;
  if (share <= 0.1) return 1;
  if (share <= 0.25) return 2;
  return share <= 0.5 ? 3 : 4;
}

const MONO = "Geist Mono Variable, ui-monospace, monospace";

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
  // The smaller of the two axes' scales, in px a metre: what round marks are sized by.
  scale: number;
  // The narrowest gap between neighbouring aisles on screen, or null with under two aisles.
  pitch: number | null;
  toScreen(p: Point): Point;
}

// How far one axis may be stretched past the other to fill the map. The floor is a schematic,
// as in Figma's Prototype screens: a deep floor of narrow aisles reads better wider than true.
const MAX_STRETCH = 2;

// Fit the layout's nodes into width × height with padding; world y grows toward the back,
// so screen y is flipped to put the front cross-aisle at the bottom. Each axis fills its
// side of the map, stretched at most MAX_STRETCH times the other.
// `inset` keeps room clear at the top and bottom, for the map's toolbar and legend.
export function fitLayout(
  layout: LogLayout,
  width: number,
  height: number,
  pad = 24,
  inset: { top: number; bottom: number } = { top: 0, bottom: 0 },
): Fit {
  const xs = layout.nodes.map((n) => n.x);
  const ys = layout.nodes.map((n) => n.y);
  const [minX, maxX, minY, maxY] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const usable = Math.max(1, height - inset.top - inset.bottom);
  const fillX = (width - 2 * pad) / Math.max(1, maxX - minX);
  const fillY = (usable - 2 * pad) / Math.max(1, maxY - minY);
  const sx = Math.min(fillX, fillY * MAX_STRETCH);
  const sy = Math.min(fillY, fillX * MAX_STRETCH);
  const offX = (width - (maxX - minX) * sx) / 2;
  const offY = (usable - (maxY - minY) * sy) / 2;
  const bottom = height - inset.bottom;
  const node = new Map(layout.nodes.map((n) => [n.id, n]));
  const fronts = layout.aisles
    .map((a) => node.get(a.entry)?.x)
    .filter((x): x is number => x !== undefined)
    .sort((a, b) => a - b);
  const gaps = fronts.slice(1).map((x, i) => x - fronts[i]!).filter((d) => d > 0);
  return {
    scale: Math.min(sx, sy),
    pitch: gaps.length ? Math.min(...gaps) * sx : null,
    toScreen: (p) => ({ x: offX + (p.x - minX) * sx, y: bottom - offY - (p.y - minY) * sy }),
  };
}

// An aisle on screen, in Figma's proportions of its pitch (72 px there): a 24 px lane between
// two 22 px racks, back to back with the next aisle's. Without a pitch, the lane follows the scale.
export function aisleBox(fit: Fit): { half: number; rack: number } {
  if (fit.pitch === null) {
    const half = Math.max(2, fit.scale * 0.6);
    return { half, rack: half * 1.2 };
  }
  return { half: Math.max(2, fit.pitch / 6), rack: Math.max(2, (fit.pitch * 22) / 72) };
}

// The half of the floor away from a point (world x), where a docked card hides nothing near it.
export function farSide(layout: LogLayout, x: number): "left" | "right" {
  const xs = layout.nodes.map((n) => n.x);
  return x <= (Math.min(...xs) + Math.max(...xs)) / 2 ? "right" : "left";
}

// A dashed line, since PixiJS strokes are solid.
function dashed(g: Graphics, a: Point, b: Point, color: number, width = 1, dash = 3, gap = 2): void {
  const length = Math.hypot(b.x - a.x, b.y - a.y);
  if (length === 0) return;
  const ux = (b.x - a.x) / length;
  const uy = (b.y - a.y) / length;
  for (let d = 0; d < length; d += dash + gap) {
    const e = Math.min(length, d + dash);
    g.moveTo(a.x + ux * d, a.y + uy * d).lineTo(a.x + ux * e, a.y + uy * e);
  }
  g.stroke({ width, color });
}

function dashedRect(g: Graphics, x: number, y: number, w: number, h: number, color: number): void {
  const corners = [
    { x, y },
    { x: x + w, y },
    { x: x + w, y: y + h },
    { x, y: y + h },
  ];
  for (let i = 0; i < 4; i++) dashed(g, corners[i]!, corners[(i + 1) % 4]!, color);
}

// The Figma gate icon (two posts, two rails) drawn at a point, `size` px square.
function gateGlyph(g: Graphics, at: Point, size: number, color: number): void {
  const s = size / 16;
  const x = (v: number) => at.x + (v - 8) * s;
  const y = (v: number) => at.y + (v - 8) * s;
  g.moveTo(x(3.33), y(13.33)).lineTo(x(3.33), y(3.33));
  g.moveTo(x(12.67), y(13.33)).lineTo(x(12.67), y(3.33));
  g.moveTo(x(3.33), y(6)).lineTo(x(12.67), y(6));
  g.moveTo(x(3.33), y(9.33)).lineTo(x(12.67), y(9.33));
  g.stroke({ width: Math.max(1, 1.5 * s), color, cap: "round" });
}

function label(text: string, color: number, size = 10): Text {
  return new Text({ text, style: { fontFamily: MONO, fontSize: size, fill: color } });
}

// The aisle lane's half-width on screen.
export const laneHalf = (fit: Fit) => aisleBox(fit).half;

export function drawFloor(layout: LogLayout, fit: Fit, palette: Palette): Container {
  const floor = new Container();
  const g = new Graphics();
  const node = new Map(layout.nodes.map((n) => [n.id, n]));
  const { half, rack: rackWidth } = aisleBox(fit);
  for (const aisle of layout.aisles) {
    const front = fit.toScreen(node.get(aisle.entry)!);
    const back = fit.toScreen(node.get(aisle.exit)!);
    const top = Math.min(front.y, back.y);
    const length = Math.abs(front.y - back.y);
    for (const side of [-1, 1]) {
      const x = side < 0 ? front.x - half - rackWidth : front.x + half;
      g.roundRect(x, top, rackWidth, length, Math.min(2, rackWidth / 3)).fill(palette.rack);
    }
    g.rect(front.x - half, top, half * 2, length).fill(palette.lane).stroke({ width: 1, color: palette.laneEdge, alignment: 1 });
    // Shelf lines across the racks at each slot.
    for (const slot of aisle.slots) {
      const s = fit.toScreen(node.get(slot)!);
      for (const side of [-1, 1]) {
        const x = side < 0 ? front.x - half - rackWidth : front.x + half;
        g.moveTo(x, s.y).lineTo(x + rackWidth, s.y);
      }
    }
    g.stroke({ width: 1, color: palette.shelf, alpha: 0.6 });
  }
  for (const n of layout.nodes) {
    if (n.kind === "corridor" || n.kind === "depot") {
      const p = fit.toScreen(n);
      g.circle(p.x, p.y, Math.max(2, fit.scale * 0.4)).fill(palette.corridor);
    }
  }
  const marks = floorMarks(layout);
  const unit = Math.max(3, fit.scale);
  for (const m of marks.staging) {
    const p = fit.toScreen(m);
    g.roundRect(p.x - unit * 0.9, p.y - unit * 0.9, unit * 1.8, unit * 1.8, 2).fill(palette.staging);
  }
  for (const m of marks.parking) {
    const p = fit.toScreen(m);
    g.roundRect(p.x - unit * 1.4, p.y - unit, unit * 2.8, unit * 2, 2).stroke({ width: 1, color: palette.parking });
  }
  for (const m of marks.reserve) {
    const p = fit.toScreen(m);
    g.roundRect(p.x - unit * 0.8, p.y - unit * 0.45, unit * 1.6, unit * 0.9, 1.5).fill(palette.reserve);
  }
  // Docks: a muted tile with a dark bar along its wall side.
  for (const m of marks.docks) {
    const p = fit.toScreen(m);
    const w = unit * 2;
    const h = unit * 0.8;
    g.rect(p.x - w / 2, p.y - h / 2, w, h).fill(palette.dock.fill).stroke({ width: 1, color: palette.dock.edge, alignment: 1 });
    g.rect(p.x - w / 2, p.y + h / 2 - 3, w, 3).fill(palette.dock.bar);
  }
  for (const m of marks.overflow) {
    const p = fit.toScreen(m);
    dashedRect(g, p.x - half * 2.6, p.y - half * 0.7, half * 1.6, half * 1.4, palette.overflow);
  }
  floor.addChild(g);
  // Aisle names at the back of each aisle, where there's room for them.
  const fronts = layout.aisles.map((a) => fit.toScreen(node.get(a.entry)!).x).sort((a, b) => a - b);
  const spacing = Math.min(...fronts.slice(1).map((x, i) => x - fronts[i]!));
  // Every aisle where there's room, else every second or third.
  const every = layout.aisles.length > 1 ? Math.ceil(26 / Math.max(1, spacing)) : 1;
  if (layout.aisles.length && every <= 3) {
    for (const [i, aisle] of layout.aisles.entries()) {
      if (i % every) continue;
      // Over the aisle's top end, whichever end that is: a serpentine floor alternates them.
      const ends = [fit.toScreen(node.get(aisle.entry)!), fit.toScreen(node.get(aisle.exit)!)];
      const top = ends[0]!.y < ends[1]!.y ? ends[0]! : ends[1]!;
      const name = label(aisle.id, palette.label);
      name.anchor.set(0.5, 1);
      name.position.set(top.x, top.y - 6);
      floor.addChild(name);
    }
  }
  return floor;
}

interface Marker {
  root: Container;
  body: Graphics; // tinted with the state's colour
  ring: Graphics; // the hollow state's outline, tinted
}

// A person: a disc in a floor-coloured knock-out ring. A vehicle: a rounded square (longer
// for a reach truck, which takes two lane slots) with a notch at its front.
function marker(kind: AgentKind, radius: number, palette: Palette): Marker {
  const root = new Container();
  if (kind === "picker") {
    const knock = new Graphics().circle(0, 0, radius + 1.5).fill(palette.knockout);
    const body = new Graphics().circle(0, 0, radius).fill(0xffffff);
    const ring = new Graphics().circle(0, 0, radius - 0.75).fill(palette.knockout).stroke({ width: 1.5, color: 0xffffff });
    root.addChild(knock, body, ring);
    return { root, body, ring };
  }
  const length = kind === "reach_truck" ? radius * 3.2 : radius * 2.4;
  const width = radius * 2.1;
  const corner = Math.min(3, width / 4);
  const knock = new Graphics().roundRect(-length / 2 - 1.5, -width / 2 - 1.5, length + 3, width + 3, corner + 1.5).fill(palette.knockout);
  const body = new Graphics().roundRect(-length / 2, -width / 2, length, width, corner).fill(0xffffff);
  const ring = new Graphics()
    .roundRect(-length / 2 + 0.75, -width / 2 + 0.75, length - 1.5, width - 1.5, corner)
    .fill(palette.knockout)
    .stroke({ width: 1.5, color: 0xffffff });
  // The heading notch: vehicles point along +x until rotated.
  const notch = new Graphics().rect(length / 2 - 3.5, -width * 0.3, 2, width * 0.6).fill(palette.knockout);
  root.addChild(knock, body, ring, notch);
  return { root, body, ring };
}

export class AgentLayer {
  readonly container = new Container();
  private readonly markers = new Map<string, Marker>();
  private readonly halo: Graphics;
  private readonly name: Text;
  private selected: string | null = null;

  // `onSelect` is called with an agent's id when it is clicked.
  constructor(
    agents: { id: string; kind: AgentKind }[],
    private readonly radius: number,
    private readonly palette: Palette,
    onSelect?: (id: string) => void,
  ) {
    this.halo = new Graphics().circle(0, 0, radius + 4.5).stroke({ width: 2, color: palette.selected });
    this.halo.visible = false;
    this.container.addChild(this.halo);
    for (const { id, kind } of agents) {
      const m = marker(kind, radius, palette);
      if (onSelect) {
        m.root.eventMode = "static";
        m.root.cursor = "pointer";
        m.root.hitArea = new Circle(0, 0, Math.max(10, radius * 2));
        m.root.on("pointertap", () => onSelect(id));
      }
      this.markers.set(id, m);
      this.container.addChild(m.root);
    }
    this.name = label("", palette.agent.moving.color, 11);
    this.name.anchor.set(1, 0.5);
    this.name.visible = false;
    this.container.addChild(this.name);
  }

  select(id: string | null): void {
    this.selected = id;
    if (id === null) {
      this.halo.visible = false;
      this.name.visible = false;
    }
  }

  // `heading` is in world radians; the screen's y is flipped, so it turns the other way.
  update(id: string, at: Point, state: AgentState, heading = 0, visible = true): void {
    const m = this.markers.get(id);
    if (!m) return;
    m.root.visible = visible;
    m.root.position.set(at.x, at.y);
    m.root.rotation = -heading;
    const look = this.palette.agent[state];
    m.body.visible = !look.hollow;
    m.ring.visible = look.hollow;
    m.body.tint = look.color;
    m.ring.tint = look.color;
    if (id === this.selected) {
      this.halo.visible = visible;
      this.halo.position.set(at.x, at.y);
      this.name.text = id;
      this.name.visible = visible;
      this.name.position.set(at.x - this.radius - 8, at.y);
    }
  }
}

// Each aisle's lane, tinted by congestion: the heat ramp at 60% over the lane. An empty
// aisle shows the plain lane underneath.
export class AisleLayer {
  readonly container = new Container();
  private readonly lanes = new Map<string, Graphics>();

  constructor(
    layout: LogLayout,
    fit: Fit,
    private readonly palette: Palette,
  ) {
    const node = new Map(layout.nodes.map((n) => [n.id, n]));
    const half = laneHalf(fit);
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

  set(aisle: string, step: 0 | 1 | 2 | 3 | 4): void {
    const lane = this.lanes.get(aisle);
    if (!lane) return;
    lane.alpha = step === 0 ? 0 : 0.6;
    if (step) lane.tint = this.palette.heat[step - 1]!;
  }
}

// A held aisle: gated at the cap (orange) or held for a truck inside (amber), with the gate
// glyph on a tile at its entry. An open gate draws nothing.
export class GateLayer {
  readonly container = new Container();
  private readonly aisles = new Map<string, { gated: Container; held: Container }>();

  constructor(layout: LogLayout, fit: Fit, palette: Palette) {
    const node = new Map(layout.nodes.map((n) => [n.id, n]));
    const half = laneHalf(fit);
    const tile = Math.max(10, Math.min(16, half * 2 + 4));
    for (const aisle of layout.aisles) {
      const front = fit.toScreen(node.get(aisle.entry)!);
      const back = fit.toScreen(node.get(aisle.exit)!);
      const top = Math.min(front.y, back.y);
      const length = Math.abs(front.y - back.y);
      const build = (look: { fill: number; edge: number }) => {
        const c = new Container();
        const g = new Graphics()
          .rect(front.x - half, top, half * 2, length)
          .fill(look.fill)
          .stroke({ width: 1, color: look.edge, alignment: 1 });
        const at = { x: front.x, y: front.y + tile / 2 + 2 };
        g.roundRect(at.x - tile / 2, at.y - tile / 2, tile, tile, 3).fill(look.fill).stroke({ width: 1, color: look.edge });
        gateGlyph(g, at, tile * 0.75, look.edge);
        c.addChild(g);
        c.visible = false;
        this.container.addChild(c);
        return c;
      };
      this.aisles.set(aisle.id, { gated: build(palette.gated), held: build(palette.held) });
    }
  }

  set(aisle: string, state: GateState): void {
    const a = this.aisles.get(aisle);
    if (!a) return;
    a.gated.visible = state === "closed";
    a.held.visible = state === "truck" || state === "backout";
  }
}

// Waiting tasks as small diamonds on the rack beside their node; the depot's marker carries
// the number of pick lists waiting.
export class MarkerLayer {
  readonly container = new Container();
  private readonly g = new Graphics();
  private readonly depotLabel: Text;

  constructor(
    private readonly layout: LogLayout,
    private readonly fit: Fit,
    private readonly palette: Palette,
  ) {
    this.depotLabel = label("", palette.label);
    this.container.addChild(this.g, this.depotLabel);
  }

  update(tasks: TaskInfo[]): void {
    const size = Math.max(3, this.fit.scale * 0.35);
    const side = laneHalf(this.fit) * 1.8;
    this.g.clear();
    this.depotLabel.visible = false;
    for (const mark of markerPositions(tasks, this.layout)) {
      const p = this.fit.toScreen(mark);
      const isDepot = mark.tasks[0]!.node === null;
      const x = isDepot ? p.x + size * 3 : p.x - side;
      const y = p.y;
      this.g
        .poly([x, y - size, x + size, y, x, y + size, x - size, y])
        .fill(this.palette.task)
        .stroke({ width: 1, color: this.palette.knockout });
      if (isDepot) {
        this.depotLabel.text = `${mark.tasks.length} ${mark.tasks.length === 1 ? "list" : "lists"} waiting`;
        this.depotLabel.position.set(x + size * 2, y - 6);
        this.depotLabel.visible = true;
      }
    }
  }
}

// Trucks at the docks: a trailer over the dock tile, with its departure time (outbound) or
// its pallets (inbound) beneath.
export class TruckLayer {
  readonly container = new Container();
  private readonly g = new Graphics();
  private readonly labels = new Map<string, Text>();

  constructor(
    private readonly layout: LogLayout,
    private readonly fit: Fit,
    private readonly palette: Palette,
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
    for (const l of this.labels.values()) l.visible = false;
    for (const truck of trucks) {
      const node = nodes.get(truck.dock);
      if (!node) continue;
      const p = this.fit.toScreen(node);
      const color = this.palette.truck[truck.kind];
      this.g
        .roundRect(p.x - unit * 0.8, p.y + unit * 0.5, unit * 1.6, unit * 1.3, 2)
        .fill({ color, alpha: 0.15 })
        .stroke({ width: 1.5, color });
      let text = this.labels.get(truck.dock);
      if (!text) {
        text = label("", this.palette.label, 9);
        this.labels.set(truck.dock, text);
        this.container.addChild(text);
      }
      // Short enough to sit under neighbouring docks: "in 20" pallets, "out 10:00".
      text.text =
        truck.kind === "inbound" ? `in ${truck.pallets ?? "?"}` : `out ${truck.departs !== null ? this.clockText(truck.departs).slice(0, 5) : "?"}`;
      text.anchor.set(0.5, 0);
      text.position.set(p.x, p.y + unit * 1.95 + (row.get(truck.dock) ?? 0) * 11);
      text.visible = true;
    }
  }
}

// Slots an overflow pallet was just put in, outlined by the placer's rule: orange near its
// face, amber split, grey nearest.
export class PlaceLayer {
  readonly container = new Container();
  private readonly g = new Graphics();

  constructor(
    private readonly layout: LogLayout,
    private readonly fit: Fit,
    private readonly palette: Palette,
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
        this.g.roundRect(p.x - r, p.y - r, r * 2, r * 2, 2).stroke({ width: 1.5, color: this.palette.place[place.rule] });
      }
    }
  }
}

// The slots of the faces flagged scans name ("A03.s07.R2" is slot "A03.s07"), each once.
export function flagSlots(flags: FlagEvent[]): string[] {
  return [...new Set(flags.map((f) => f.location.slice(0, f.location.lastIndexOf("."))))];
}

// Faces the anomaly detector flagged in the last few minutes, ringed in red at their slot.
export class FlagLayer {
  readonly container = new Container();
  private readonly g = new Graphics();

  constructor(
    private readonly layout: LogLayout,
    private readonly fit: Fit,
    private readonly palette: Palette,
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
      this.g.circle(p.x, p.y, r).stroke({ width: 2, color: this.palette.flag });
    }
  }
}

// The selected worker's way to their task: a dashed orange line to a ringed target.
export class TargetLayer {
  readonly container = new Container();
  private readonly g = new Graphics();

  constructor(private readonly palette: Palette) {
    this.container.addChild(this.g);
  }

  update(from: Point | null, to: Point | null): void {
    this.g.clear();
    if (!from || !to) return;
    dashed(this.g, from, to, this.palette.selected, 1.5, 4, 3);
    this.g.circle(to.x, to.y, 6).fill(this.palette.knockout).stroke({ width: 1.5, color: this.palette.selected });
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

export async function createApp(host: HTMLElement, background: number): Promise<Application> {
  const app = new Application();
  await app.init({ resizeTo: host, background, antialias: true, resolution: window.devicePixelRatio || 1, autoDensity: true });
  host.appendChild(app.canvas);
  return app;
}
