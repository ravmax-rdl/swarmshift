import { useEffect, useMemo, useState } from "react";
import { Card } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import { BoardView } from "../board/BoardView";
import type { GridSummary } from "../grid/types";
import { loadLogFromUrl } from "../log/load";
import type { RunLog } from "../log/types";
import { FlowCard } from "../panels/FlowCard";
import type { ModelsManifest } from "../panels/model";
import { ModelsCard } from "../panels/ModelsCard";
import { buildFloorState } from "../replay/floorstate";
import { buildTimeline } from "../replay/timeline";
import { ReplayView } from "../ReplayView";
import { runUrl, type Source } from "../source";
import { aisleFocus, calloutAt, type Moment } from "./anchors";
import { makeCommand, type ReplayScene, SCENES, sceneById, sceneRefusal } from "./scenes";

interface Props {
  id: number;
  source: Source;
  apiBase: string;
  loadSummary(suite: string): Promise<GridSummary | null>;
  loadModels(): Promise<ModelsManifest | null>;
}

const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

function Note({ children }: { children: React.ReactNode }) {
  return (
    <Card className="p-6 text-xs" data-testid="director-note">
      {children}
    </Card>
  );
}

// The callout for the moment the replay has reached, fading as it changes.
function Callout({ scene, moment, tMs }: { scene: ReplayScene; moment: Moment; tMs: number }) {
  const callout = calloutAt(scene.callouts, tMs, moment.t, moment);
  return (
    <div
      className={cn(
        "mb-2 min-h-12 rounded-lg border border-border bg-card px-4 py-2.5 text-sm text-foreground transition-opacity duration-500",
        callout ? "opacity-100" : "opacity-0",
      )}
      data-testid="callout"
      aria-live="polite"
    >
      {callout?.text(moment)}
    </div>
  );
}

function ReplayDirector({
  scene,
  source,
  apiBase,
  loadModels,
}: {
  scene: ReplayScene;
  source: Source;
  apiBase: string;
  loadModels(): Promise<ModelsManifest | null>;
}) {
  const listed = new Set(source.runs.map((r) => r.id));
  const missing = scene.runs.filter((id) => !listed.has(id));
  const [logs, setLogs] = useState<RunLog[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [models, setModels] = useState<ModelsManifest | null | undefined>(undefined);
  useEffect(() => {
    void loadModels().then(setModels);
  }, [loadModels]);
  useEffect(() => {
    if (missing.length) return;
    Promise.all(scene.runs.map((id) => loadLogFromUrl(runUrl(source.kind, apiBase, id))))
      .then(setLogs)
      .catch((e) => setError(message(e)));
  }, [scene, source, apiBase, missing.length]);

  const staged = useMemo(() => {
    if (!logs) return null;
    const log = logs[scene.anchorRun]!;
    const timeline = buildTimeline(log);
    const moment = scene.moment(log, timeline, buildFloorState(log, timeline));
    if (!moment) return { moment: null };
    return {
      moment,
      startMs: Math.max(0, moment.t - scene.leadMs),
      focus: scene.frameAisle && moment.aisle ? aisleFocus(log.header.layout, moment.aisle) : null,
      selected: scene.select && moment.agent ? { pane: scene.anchorRun, agent: moment.agent } : null,
    };
  }, [logs, scene]);

  if (models === undefined) return <p>Loading scene {scene.id}…</p>;
  const refusal = sceneRefusal(scene, models);
  if (refusal) return <Note>{refusal}</Note>;
  if (missing.length) {
    return (
      <Note>
        <p className="text-foreground">
          Scene {scene.id} needs {missing.join(" and ")}, which {missing.length > 1 ? "aren't" : "isn't"} among these
          runs.
        </p>
        {missing.map((id) => (
          <p key={id} className="mt-2">
            Make it with <code className="text-foreground">{makeCommand(id)}</code>
          </p>
        ))}
      </Note>
    );
  }
  if (error) return <Note>{error}</Note>;
  if (!logs || !staged) return <p>Loading scene {scene.id}…</p>;
  if (!staged.moment) {
    return (
      <Note>
        Scene {scene.id} looks for a moment that {scene.runs[scene.anchorRun]} doesn't have.
      </Note>
    );
  }
  const { moment } = staged;
  return (
    <ReplayView
      logs={logs}
      startMs={staged.startMs!}
      speed={scene.speed}
      autoplay
      focus={staged.focus}
      selected={staged.selected}
      overlay={(tMs) => <Callout scene={scene} moment={moment} tMs={tMs} />}
      aside={
        models && scene.aside === "models" ? (
          <ModelsCard models={models} />
        ) : models && scene.aside === "flow" ? (
          <FlowCard models={models} />
        ) : undefined
      }
    />
  );
}

// `?scene=N`: a scripted take for the video, the same every time (spec §5.10).
export function Director({ id, source, apiBase, loadSummary, loadModels }: Props) {
  const scene = sceneById(id);
  if (!scene) {
    return (
      <Note>
        There is no scene {id}. The scenes are {SCENES.map((s) => s.id).join(", ")}.
      </Note>
    );
  }
  return (
    <section data-testid="director">
      <h2 className="mb-3 text-xs tracking-wide text-muted-foreground uppercase" data-testid="scene-title">
        Scene {scene.id} · {scene.title}
      </h2>
      {scene.kind === "board" ? (
        <BoardView load={loadSummary} scenario={scene.scenario} metric={scene.metric} />
      ) : (
        <ReplayDirector scene={scene} source={source} apiBase={apiBase} loadModels={loadModels} />
      )}
    </section>
  );
}
