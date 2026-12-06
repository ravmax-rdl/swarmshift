import { useCallback, useEffect, useMemo, useState } from "react";
import { BoardView } from "./board/BoardView";
import { Director } from "./director/Director";
import { RunForm } from "./controls/RunForm";
import { loadLogFromBytes, loadLogFromUrl } from "./log/load";
import type { RunLog } from "./log/types";
import { ReplayView } from "./ReplayView";
import { currentRun, waitForApi } from "./runs";
import { cn } from "@/lib/utils";
import { ModelsCard } from "./panels/ModelsCard";
import type { ModelsManifest } from "./panels/model";
import { loadModels, loadSummary, type RunInfo, resolveSource, type Source, type SourceKind } from "./source";
import "./app.css";

export const API_BASE: string = import.meta.env.VITE_API_BASE ?? "";
const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

// up: the API answers, so new runs can be asked for. waking: a hosted API is configured but
// asleep; saved runs play while the viewer keeps asking. down: it never answered.
type ApiState = "none" | "up" | "waking" | "down";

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
  // The models card sits beside a run that used trained models.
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

  return (
    <main
      className="mx-auto max-w-[1400px] p-4"
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault();
        void openFile(e.dataTransfer.files[0]);
      }}
    >
      <header className="mb-4 flex items-center gap-6">
        <h1>
          <img src="./logo.svg" alt="Swarmshift" className="block h-5 w-auto" />
        </h1>
        <nav aria-label="Views" className="flex gap-4 text-xs">
          {[
            { id: "replay", name: "Replay", href: "?" },
            { id: "board", name: "KPI board", href: "?view=board" },
          ].map((v) => (
            <a
              key={v.id}
              href={v.href}
              aria-current={v.id === view ? "page" : undefined}
              className={cn("hover:text-foreground", v.id === view && "text-foreground underline underline-offset-4")}
            >
              {v.name}
            </a>
          ))}
        </nav>
      </header>
      {error && (
        <p className="text-bad" data-testid="error">
          {error}
        </p>
      )}
      {view === "scene" ? (
        ready &&
        source && (
          <Director
            id={Number(scene)}
            source={source}
            apiBase={API_BASE}
            loadSummary={loadBoard}
            loadModels={loadManifest}
          />
        )
      ) : view === "board" ? (
        ready && <BoardView load={loadBoard} hasRun={(id) => runs.some((r) => r.id === id)} />
      ) : logs ? (
        <ReplayView
          logs={logs}
          startMs={Number(params.get("t") ?? 0) || 0}
          runs={runs}
          runId={source?.runId}
          apiBase={api === "up" && source?.kind === "api" ? API_BASE : undefined}
          aside={usedModels && models && logs.length === 1 ? <ModelsCard models={models} /> : undefined}
        />
      ) : (
        ready && (
          <label className="block rounded-2xl border border-dashed border-input p-12 text-center">
            Drop a run log here, or choose one:{" "}
            <input type="file" accept=".gz,.json" onChange={(e) => void openFile(e.target.files?.[0])} />
          </label>
        )
      )}
      {view === "replay" && api === "up" && (
        <RunForm
          key={logs?.[0]?.header.params_hash ?? "none"}
          apiBase={API_BASE}
          current={logs?.[0] ? currentRun(logs[0].header) : undefined}
        />
      )}
      {view === "replay" && api === "waking" && (
        <p className="mt-3 text-xs" data-testid="api-waking">
          Waking the run server. Saved runs play meanwhile, and the form for new runs appears here once it
          answers.
        </p>
      )}
      {view === "replay" && api === "down" && <p className="mt-3 text-xs">The run server isn't answering, so only saved runs can play.</p>}
      {view === "replay" && runs.length > 1 && (
        <nav className="mt-3 flex flex-wrap gap-3">
          {runs.map((r) => (
            <a key={r.id} className="hover:text-foreground" href={`?run=${encodeURIComponent(r.id)}`}>
              {r.id}
            </a>
          ))}
        </nav>
      )}
    </main>
  );
}
