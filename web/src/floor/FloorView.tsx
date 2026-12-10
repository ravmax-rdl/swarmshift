import { type Application, Container } from "pixi.js";
import { type RefObject, useEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";
import { DRAG_TYPE } from "../branch";
import type { Theme } from "../design/tokens";
import type { LogLayout } from "../log/types";
import { formatClock, type PlaybackClock } from "../replay/clock";
import { type Heat, heatShare } from "../replay/feed";
import type { FloorState } from "../replay/floorstate";
import type { Timeline } from "../replay/timeline";
import {
  AgentLayer,
  AisleLayer,
  Camera,
  congestion,
  createApp,
  type DragItem,
  drawFloor,
  type Fit,
  FlagLayer,
  type Focus,
  fitLayout,
  floorPalette,
  GateLayer,
  heatStep,
  laneHalf,
  MarkerLayer,
  nearest,
  PlaceLayer,
  TargetLayer,
  TruckLayer,
} from "./draw";

interface Props {
  layout: LogLayout;
  shiftStart: string;
  timeline: Timeline;
  floor: FloorState;
  clock: PlaybackClock;
  // Whether this view's ticker advances the clock: one view does when two share a clock.
  drivesClock?: boolean;
  selected?: string | null;
  onSelect?(agent: string): void;
  focus?: Focus | null;
  // A task dropped on a worker (or on the vehicle they drive), or a vehicle on a dock,
  // staging lane or parking bay.
  onDropItem?(item: DragItem, target: string): void;
  theme: Theme;
  // Lanes tinted by who is in them now (map), or by the share of the shift so far they spent
  // at the cap (heat, once its samples are built).
  heat?: Heat | null;
  follow?: string | null; // an agent the camera keeps in frame
  inset?: { top: number; bottom: number }; // room kept clear for the map's toolbar and legend
  className?: string;
}

const DROP_REACH_PX = 18;
const FOLLOW_HALF_M = { x: 14, y: 10 }; // the box kept around a followed agent, in metres

// The host's size, settled: the scene is rebuilt to fit it, so not on every frame of a drag.
function useSettledSize(el: RefObject<HTMLDivElement | null>): { width: number; height: number } | null {
  const [size, setSize] = useState<{ width: number; height: number } | null>(null);
  useEffect(() => {
    const node = el.current;
    if (!node) return;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const measure = () => setSize({ width: Math.round(node.clientWidth), height: Math.round(node.clientHeight) });
    measure();
    const observer = new ResizeObserver(() => {
      clearTimeout(timer);
      timer = setTimeout(measure, 150);
    });
    observer.observe(node);
    return () => {
      clearTimeout(timer);
      observer.disconnect();
    };
  }, [el]);
  return size;
}

// Mounts a PixiJS application; its ticker drives the playback clock and redraws the floor.
// Selection and focus are read from refs, so changing them doesn't rebuild the scene.
export function FloorView({
  layout,
  shiftStart,
  timeline,
  floor,
  clock,
  drivesClock = true,
  selected = null,
  onSelect,
  focus = null,
  onDropItem,
  theme,
  heat = null,
  follow = null,
  inset = { top: 0, bottom: 0 },
  className,
}: Props) {
  const host = useRef<HTMLDivElement>(null);
  const size = useSettledSize(host);
  const scene = useRef<{ fit: Fit; camera: Camera } | null>(null);
  const selectedRef = useRef(selected);
  const onSelectRef = useRef(onSelect);
  const heatRef = useRef(heat);
  const followRef = useRef(follow);
  const focusRef = useRef<{ focus: Focus | null; seen: boolean }>({ focus, seen: false });
  selectedRef.current = selected;
  onSelectRef.current = onSelect;
  heatRef.current = heat;
  if (followRef.current !== follow) {
    followRef.current = follow;
    if (!follow) focusRef.current = { focus, seen: false }; // back to the whole floor
  }
  if (focusRef.current.focus !== focus) focusRef.current = { focus, seen: false };

  useEffect(() => {
    const el = host.current;
    if (!el || !size) return;
    let app: Application | null = null;
    let cancelled = false;
    const palette = floorPalette(theme);
    createApp(el, palette.background).then((created) => {
      if (cancelled) {
        created.destroy(true);
        return;
      }
      app = created;
      const width = size.width || 800;
      const height = size.height || 480;
      const fit = fitLayout(layout, width, height, Math.min(32, Math.round(Math.min(width, height - inset.top - inset.bottom) * 0.06)), inset);
      const world = new Container();
      app.stage.addChild(world);
      const camera = new Camera(world, fit, width, height);
      scene.current = { fit, camera };
      world.addChild(drawFloor(layout, fit, palette));
      const aisles = new AisleLayer(layout, fit, palette);
      const places = new PlaceLayer(layout, fit, palette);
      const flags = new FlagLayer(layout, fit, palette);
      const gates = new GateLayer(layout, fit, palette);
      const markers = new MarkerLayer(layout, fit, palette);
      const trucks = new TruckLayer(layout, fit, palette, (t) => formatClock(shiftStart, t));
      const target = new TargetLayer(palette);
      const agents = new AgentLayer(
        timeline.agents.map((id) => ({ id, kind: timeline.kindOf(id) })),
        // Figma's dots fill a little under half their lane.
        Math.min(6.75, Math.max(3, laneHalf(fit) * 0.8)),
        palette,
        (id) => onSelectRef.current?.(id),
      );
      for (const layer of [aisles, gates, places, flags, markers, trucks, target, agents]) world.addChild(layer.container);
      const nodes = new Map(layout.nodes.map((n) => [n.id, n]));
      let firstFrame = true;
      const draw = () => {
        const t = clock.tMs;
        const occupancy = floor.occupancy(t);
        const shares = heatRef.current;
        for (const aisle of layout.aisles) {
          gates.set(aisle.id, timeline.gateAt(aisle.id, t));
          aisles.set(
            aisle.id,
            shares ? heatStep(heatShare(shares, aisle.id, t)) : congestion(occupancy.get(aisle.id) ?? 0, floor.kStar),
          );
        }
        markers.update(floor.waitingTasks(t));
        trucks.update(floor.trucksAt(t));
        places.update(floor.placesAt(t));
        flags.update(floor.flaggedAt(t));
        const picked = selectedRef.current;
        agents.select(picked);
        for (const id of timeline.agents) {
          const at = fit.toScreen(timeline.positionAt(id, t));
          // A person riding a vehicle is drawn as the vehicle; people absent all shift aren't drawn.
          const shown = !timeline.absent(id) && !timeline.ridingAt(id, t);
          agents.update(id, at, timeline.stateAt(id, t), timeline.headingAt(id, t), shown);
        }
        // The selected worker's way to the task they are on.
        const call = picked ? floor.assignAt(picked, t) : null;
        const task = call ? floor.tasks.get(call.task) : undefined;
        const goal = task && task.node !== null && (task.ended === null || t < task.ended) ? nodes.get(task.node) : undefined;
        const where = picked ? timeline.positionAt(timeline.ridingAt(picked, t) ?? picked, t) : null;
        target.update(where && goal ? fit.toScreen(where) : null, goal ? fit.toScreen(goal) : null);
        const followed = followRef.current;
        if (followed) {
          const p = timeline.positionAt(timeline.ridingAt(followed, t) ?? followed, t);
          camera.frame({ x0: p.x - FOLLOW_HALF_M.x, y0: p.y - FOLLOW_HALF_M.y, x1: p.x + FOLLOW_HALF_M.x, y1: p.y + FOLLOW_HALF_M.y });
        } else {
          const framing = focusRef.current;
          if (!framing.seen) {
            camera.frame(framing.focus, firstFrame);
            framing.seen = true;
          }
        }
        camera.apply();
        firstFrame = false;
      };
      app.ticker.add((ticker) => {
        if (drivesClock) clock.tick(ticker.deltaMS);
        draw();
      });
      draw();
    });
    return () => {
      cancelled = true;
      scene.current = null;
      app?.destroy(true);
    };
  }, [layout, shiftStart, timeline, floor, clock, drivesClock, theme, size, inset.top, inset.bottom]);

  // Where a drop lands: the worker nearest the pointer for a task, the place for a vehicle.
  const dropTarget = (item: DragItem, clientX: number, clientY: number): string | null => {
    const el = host.current;
    const s = scene.current;
    if (!el || !s) return null;
    const box = el.getBoundingClientRect();
    const at = s.camera.unproject(clientX - box.left, clientY - box.top);
    const t = clock.tMs;
    if (item.kind === "task") {
      const people = timeline.agents.flatMap((id) => {
        if (timeline.kindOf(id) !== "picker" || timeline.absent(id)) return [];
        // A driver is drawn as their vehicle, so the drop finds them there.
        const ride = timeline.ridingAt(id, t);
        return [{ id, ...s.fit.toScreen(timeline.positionAt(ride ?? id, t)) }];
      });
      return nearest(people, at, DROP_REACH_PX)?.id ?? null;
    }
    const places = layout.nodes
      .filter((n) => n.kind === "dock" || n.kind === "staging" || n.kind === "parking")
      .map((n) => ({ id: n.id, ...s.fit.toScreen(n) }));
    return nearest(places, at, DROP_REACH_PX * 1.5)?.id ?? null;
  };

  return (
    <div
      ref={host}
      onDragOver={(e) => {
        if (onDropItem && e.dataTransfer.types.includes(DRAG_TYPE)) {
          e.preventDefault();
          e.stopPropagation();
        }
      }}
      onDrop={(e) => {
        const raw = e.dataTransfer.getData(DRAG_TYPE);
        if (!onDropItem || !raw) return;
        e.preventDefault();
        e.stopPropagation(); // not a log file for the page to open
        const item = JSON.parse(raw) as DragItem;
        const target = dropTarget(item, e.clientX, e.clientY);
        if (target) onDropItem(item, target);
      }}
      className={cn("h-full w-full overflow-hidden", className)}
      data-testid="floor"
    />
  );
}
