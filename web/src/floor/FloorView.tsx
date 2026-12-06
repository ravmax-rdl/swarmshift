import { type Application, Container } from "pixi.js";
import { DRAG_TYPE } from "../branch";
import { useEffect, useRef } from "react";
import type { LogLayout } from "../log/types";
import { formatClock, type PlaybackClock } from "../replay/clock";
import { type FloorState, occupancyLevel } from "../replay/floorstate";
import type { Timeline } from "../replay/timeline";
import {
  AgentLayer,
  AisleLayer,
  Camera,
  createApp,
  type DragItem,
  drawFloor,
  type Fit,
  type Focus,
  fitLayout,
  GateLayer,
  MarkerLayer,
  nearest,
  FlagLayer,
  PlaceLayer,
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
  className?: string;
}

const DROP_REACH_PX = 18;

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
  className,
}: Props) {
  const host = useRef<HTMLDivElement>(null);
  const scene = useRef<{ fit: Fit; camera: Camera } | null>(null);
  const selectedRef = useRef(selected);
  const onSelectRef = useRef(onSelect);
  const focusRef = useRef<{ focus: Focus | null; seen: boolean }>({ focus, seen: false });
  selectedRef.current = selected;
  onSelectRef.current = onSelect;
  if (focusRef.current.focus !== focus) focusRef.current = { focus, seen: false };

  useEffect(() => {
    const el = host.current;
    if (!el) return;
    let app: Application | null = null;
    let cancelled = false;
    createApp(el).then((created) => {
      if (cancelled) {
        created.destroy(true);
        return;
      }
      app = created;
      const width = el.clientWidth || 800;
      const height = el.clientHeight || 480;
      const fit = fitLayout(layout, width, height, 40);
      const world = new Container();
      app.stage.addChild(world);
      const camera = new Camera(world, fit, width, height);
      scene.current = { fit, camera };
      world.addChild(drawFloor(layout, fit));
      const aisles = new AisleLayer(layout, fit);
      const places = new PlaceLayer(layout, fit);
      const flags = new FlagLayer(layout, fit);
      const gates = new GateLayer(layout, fit);
      const markers = new MarkerLayer(layout, fit);
      const trucks = new TruckLayer(layout, fit, (t) => formatClock(shiftStart, t));
      const agents = new AgentLayer(
        timeline.agents.map((id) => ({ id, kind: timeline.kindOf(id) })),
        Math.min(9, Math.max(3, fit.scale * 0.3)),
        (id) => onSelectRef.current?.(id),
      );
      for (const layer of [aisles, places, flags, gates, markers, trucks, agents]) world.addChild(layer.container);
      let firstFrame = true;
      const draw = () => {
        const t = clock.tMs;
        const occupancy = floor.occupancy(t);
        for (const aisle of layout.aisles) {
          gates.set(aisle.id, timeline.gateAt(aisle.id, t));
          aisles.set(aisle.id, occupancyLevel(occupancy.get(aisle.id) ?? 0, floor.kStar));
        }
        markers.update(floor.waitingTasks(t));
        trucks.update(floor.trucksAt(t));
        places.update(floor.placesAt(t));
        flags.update(floor.flaggedAt(t));
        agents.select(selectedRef.current);
        for (const id of timeline.agents) {
          const at = fit.toScreen(timeline.positionAt(id, t));
          // A person riding a vehicle is drawn as the vehicle; people absent all shift aren't drawn.
          const shown = !timeline.absent(id) && !timeline.ridingAt(id, t);
          agents.update(id, at, timeline.stateAt(id, t), timeline.headingAt(id, t), shown);
        }
        const framing = focusRef.current;
        if (!framing.seen) {
          camera.frame(framing.focus, firstFrame);
          framing.seen = true;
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
  }, [layout, shiftStart, timeline, floor, clock, drivesClock]);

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
      className={className ?? "h-[560px] w-full overflow-hidden rounded-2xl border border-border"}
      data-testid="floor"
    />
  );
}
