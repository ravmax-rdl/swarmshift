import type { Application } from "pixi.js";
import { useEffect, useRef } from "react";
import type { LogLayout } from "../log/types";
import type { PlaybackClock } from "../replay/clock";
import type { Timeline } from "../replay/timeline";
import { AgentLayer, createApp, drawFloor, fitLayout, GateLayer } from "./draw";

interface Props {
  layout: LogLayout;
  timeline: Timeline;
  clock: PlaybackClock;
}

// Mounts a PixiJS application; its ticker drives the playback clock and moves the agents.
export function FloorView({ layout, timeline, clock }: Props) {
  const host = useRef<HTMLDivElement>(null);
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
      const fit = fitLayout(layout, el.clientWidth || 800, el.clientHeight || 480, 40);
      app.stage.addChild(drawFloor(layout, fit));
      const gates = new GateLayer(layout, fit);
      app.stage.addChild(gates.container);
      const agents = new AgentLayer(
        timeline.agents.map((id) => ({ id, kind: timeline.kindOf(id) })),
        Math.min(9, Math.max(3, fit.scale * 0.3)),
      );
      app.stage.addChild(agents.container);
      const draw = () => {
        for (const aisle of layout.aisles) gates.set(aisle.id, timeline.gateAt(aisle.id, clock.tMs));
        const t = clock.tMs;
        for (const id of timeline.agents) {
          const at = fit.toScreen(timeline.positionAt(id, t));
          // A person riding a vehicle is drawn as the vehicle; people absent all shift aren't drawn.
          const shown = !timeline.absent(id) && !timeline.ridingAt(id, t);
          agents.update(id, at, timeline.stateAt(id, t), timeline.headingAt(id, t), shown);
        }
      };
      app.ticker.add((ticker) => {
        clock.tick(ticker.deltaMS);
        draw();
      });
      draw();
    });
    return () => {
      cancelled = true;
      app?.destroy(true);
    };
  }, [layout, timeline, clock]);
  return <div ref={host} className="h-[560px] w-full overflow-hidden rounded-2xl border border-border" data-testid="floor" />;
}
