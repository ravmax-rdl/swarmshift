import { useCallback, useEffect, useMemo, useState } from "react";
import { Card } from "@/components/ui/card";
import { Icon } from "@/components/ui/icon";
import { BoardView } from "./board/BoardView";
import { RunForm } from "./controls/RunForm";
import { RunStatus } from "./controls/RunStatus";
import { Director } from "./director/Director";
import { sceneById } from "./director/scenes";
import { loadLogFromBytes, loadLogFromUrl } from "./log/load";
import type { RunLog } from "./log/types";
import type { ModelsManifest } from "./panels/model";
import { type InspectorTab, ReplayView } from "./ReplayView";
import { runNotes } from "./replay/label";
import { currentRun, waitForApi } from "./runs";
import { loadModels, loadSummary, logUrl, type RunInfo, resolveSource, type Source, type SourceKind } from "./source";
import { TopBar } from "./TopBar";
import "./app.css";

export const API_BASE: string = import.meta.env.VITE_API_BASE ?? "";
const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

// up: the API answers, so new runs can be asked for. waking: a hosted API is configured but
// asleep; saved runs play while the viewer keeps asking. down: it never answered.
type ApiState = "none" | "up" | "waking" | "down";

// "Scene 4 · title" for ?scene=4, or null for an unknown scene (the director says so).
function sceneTitle(id: string | null): string | null {
  const scene = id === null ? undefined : sceneById(Number(id));
  return scene ? `Scene ${scene.id} · ${scene.title}` : null;
}

export function App() {
  const params = useMemo(() => new URLSearchParams(window.location.search), []);
  const scene = params.get("scene");
  const view = scene !== null ? "scene" : params.get("view") === "board" ? "board" : "replay";
  const [kind, setKind] = useState<SourceKind | null>(null);
  const [logs, setLogs] = useState<RunLog[] | null>(null);
  const [source, setSource] = useState<Source | null>(null);
  const [runs, setRuns] = useState<RunInfo[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  const [api, setApi] = useState<ApiState>("none");
  const [tab, setTab] = useState<InspectorTab | undefined>(undefined);

  useEffect(() => {
    resolveSource(params, API_BASE)
      .then(async (source) => {
        setRuns(source.runs);
        setKind(source.kind);
        setSource(source);
        if (source.missing.length) setError(`Not among these runs: ${source.missing.join(", ")}`);
        if (source.kind === "api") setApi("up");
        else if (API_BASE) {
          setApi("waking");
          void waitForApi(API_BASE).then((up) => setApi(up ? "up" : "down"));
        }
        if (view === "replay" && source.logUrl) {
          const urls = [source.logUrl, ...(source.vsUrl ? [source.vsUrl] : [])];
          setLogs(await Promise.all(urls.map(loadLogFromUrl)));
        }
      })
      .catch((e) => setError(message(e)))
      .finally(() => setReady(true));
  }, [params, view]);
  const loadBoard = useCallback((suite: string) => loadSummary(kind ?? "static", API_BASE, suite), [kind]);
  const loadManifest = useCallback(() => loadModels(kind ?? "static", API_BASE), [kind]);
  const loadRun = useCallback(
    (id: string) => loadLogFromUrl(logUrl(source ?? { kind: "static", runs: [] }, API_BASE, id)),
    [source],
  );
  // The models tab sits beside a run that used trained models.
  const [models, setModels] = useState<ModelsManifest | null>(null);
  const usedModels = (logs?.[0]?.header.params?.models?.length ?? 0) > 0;
  useEffect(() => {
    if (ready && view === "replay" && usedModels) void loadManifest().then(setModels);
  }, [ready, view, usedModels, loadManifest]);

  const openFile = async (file: File | undefined) => {
    if (!file) return;
    try {
      setError(null);
      setSource(null);
      setLogs([await loadLogFromBytes(new Uint8Array(await file.arrayBuffer()))]);
    } catch (e) {
      setError(message(e));
    }
  };

  const header = logs?.[0]?.header;
  const newRun =
    view === "replay" && api === "up" ? (
      <RunForm key={header?.params_hash ?? "none"} apiBase={API_BASE} current={header ? currentRun(header) : undefined} />
    ) : view === "replay" && api === "waking" ? (
      <div className="p-4" data-testid="api-waking">
        <RunStatus state="asleep">Waking the server. Saved runs still play, and new runs open here once it answers.</RunStatus>
      </div>
    ) : undefined;

  return (
    <main
      className="flex h-full flex-col bg-page"
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault();
        void openFile(e.dataTransfer.files[0]);
      }}
    >
      <TopBar
        view={view}
        scene={sceneTitle(scene)}
        runs={runs}
        current={header ? { ...header.run, notes: runNotes(header.params) } : null}
        runSimulation={newRun ? { asleep: api !== "up", onClick: () => setTab("new") } : null}
      />
      {error && (
        <p className="flex shrink-0 items-center gap-2 border-b border-line bg-danger-subtle px-4 py-2 type-body-13 text-fg-danger" data-testid="error">
          <Icon name="alert" size={14} />
          {error}
        </p>
      )}
      {api === "down" && view === "replay" && (
        <p className="shrink-0 border-b border-line bg-warn-subtle px-4 py-2 type-body-13 text-fg-warn">
          The run server isn't answering, so only saved runs can play.
        </p>
      )}
      {view === "scene" ? (
        ready &&
        source && <Director id={Number(scene)} source={source} apiBase={API_BASE} loadSummary={loadBoard} loadModels={loadManifest} />
      ) : view === "board" ? (
        ready && <BoardView load={loadBoard} loadModels={loadManifest} hasRun={(id) => runs.some((r) => r.id === id)} />
      ) : logs ? (
        <ReplayView
          logs={logs}
          startMs={Number(params.get("t") ?? 0) || 0}
          runs={runs}
          runId={source?.runId}
          apiBase={api === "up" && source?.kind === "api" ? API_BASE : undefined}
          models={usedModels && logs.length === 1 ? models : null}
          loadRun={source ? loadRun : undefined}
          newRun={newRun}
          tab={tab}
          onTab={setTab}
        />
      ) : (
        ready && (
          <div className="flex flex-1 items-center justify-center bg-subtle p-8">
            <Card className="flex w-full max-w-md flex-col items-center gap-4 border-dashed p-10 text-center shadow-elevation-1">
              <Icon name="box" size={24} className="text-fg-tertiary" />
              <div className="flex flex-col gap-1">
                <h2 className="type-heading-16 text-fg">Open a run log</h2>
                <p className="type-body-13 text-fg-secondary">Drop a .json.gz log anywhere on the page, or choose one.</p>
              </div>
              <label className="cursor-pointer rounded-sm border border-line bg-raised px-4 py-2 type-label-13 text-fg hover:border-line-strong hover:bg-hover">
                Choose a file
                <input type="file" accept=".gz,.json" className="sr-only" onChange={(e) => void openFile(e.target.files?.[0])} />
              </label>
            </Card>
          </div>
        )
      )}
    </main>
  );
}
