import { useCallback, useEffect, useMemo, useState } from "react";
import { BoardView } from "./board/BoardView";
import { FloorView } from "./floor/FloorView";
import { Legend } from "./floor/Legend";
import { KpiStrip } from "./panels/KpiStrip";
import { OverrideCards } from "./panels/OverrideCards";
import { ReasonCard } from "./panels/ReasonCard";
import { Playback } from "./controls/Playback";
import { RunForm } from "./controls/RunForm";
import { loadLogFromBytes, loadLogFromUrl } from "./log/load";
import type { RunLog } from "./log/types";
import { formatClock, PlaybackClock } from "./replay/clock";
import { agentCount, runNotes } from "./replay/label";
import { buildFloorState } from "./replay/floorstate";
import { buildTimeline } from "./replay/timeline";
import { currentRun, waitForApi } from "./runs";
import { cn } from "@/lib/utils";
import { loadSummary, type RunInfo, resolveSource, type SourceKind } from "./source";
import "./app.css";

export const API_BASE: string = import.meta.env.VITE_API_BASE ?? "";
const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

// up: the API answers, so new runs can be asked for. waking: a hosted API is configured but
// asleep; saved runs play while the viewer keeps asking. down: it never answered.
type ApiState = "none" | "up" | "waking" | "down";

function Replay({ log, startMs }: { log: RunLog; startMs: number }) {
  const timeline = useMemo(() => buildTimeline(log), [log]);
  const floor = useMemo(() => buildFloorState(log, timeline), [log, timeline]);
  const [selected, setSelected] = useState<string | null>(null);
  const clock = useMemo(() => {
    const c = new PlaybackClock(timeline.durationMs);
    c.seek(startMs); // starts paused
    return c;
  }, [timeline, startMs]);
  const [view, setView] = useState({ tMs: clock.tMs, playing: clock.playing });
  const sync = () => setView({ tMs: clock.tMs, playing: clock.playing });
  useEffect(() => {
    const id = setInterval(() => setView({ tMs: clock.tMs, playing: clock.playing }), 100);
    return () => clearInterval(id);
  }, [clock]);
  const { run, params } = log.header;
  return (
    <section>
      <header className="mb-2 flex justify-between gap-6 text-foreground">
        <span data-testid="run-label">
          {run.scenario} · {run.policy} · seed {run.seed}
          {runNotes(params)}
        </span>
        <span data-testid="agent-count">{agentCount(timeline)}</span>
        <span data-testid="clock">{formatClock(log.header.shift_start, view.tMs)}</span>
      </header>
      <KpiStrip series={floor.kpiSeries} durationMs={timeline.durationMs} tMs={view.tMs} />
      <div className="mt-3 grid gap-3 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div>
          <FloorView
            layout={log.header.layout}
            shiftStart={log.header.shift_start}
            timeline={timeline}
            floor={floor}
            clock={clock}
            selected={selected}
            onSelect={setSelected}
          />
          <Playback clock={clock} playing={view.playing} tMs={view.tMs} onChange={sync} />
          <Legend kStar={floor.kStar} />
        </div>
        <aside className="flex flex-col gap-3">
          <ReasonCard
            agents={log.header.agents}
            shiftStart={log.header.shift_start}
            floor={floor}
            timeline={timeline}
            agent={selected}
            tMs={view.tMs}
            onPick={setSelected}
          />
          <OverrideCards overrides={floor.overrides} tMs={view.tMs} />
        </aside>
      </div>
    </section>
  );
}

export function App() {
  const params = useMemo(() => new URLSearchParams(window.location.search), []);
  const view = params.get("view") === "board" ? "board" : "replay";
  const [kind, setKind] = useState<SourceKind | null>(null);
  const [log, setLog] = useState<RunLog | null>(null);
  const [runs, setRuns] = useState<RunInfo[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  const [api, setApi] = useState<ApiState>("none");

  useEffect(() => {
    resolveSource(params, API_BASE)
      .then(async (source) => {
        setRuns(source.runs);
        setKind(source.kind);
        if (source.kind === "api") setApi("up");
        else if (API_BASE) {
          setApi("waking");
          void waitForApi(API_BASE).then((up) => setApi(up ? "up" : "down"));
        }
        if (view === "replay" && source.logUrl) setLog(await loadLogFromUrl(source.logUrl));
      })
      .catch((e) => setError(message(e)))
      .finally(() => setReady(true));
  }, [params, view]);
  const loadBoard = useCallback((suite: string) => loadSummary(kind ?? "static", API_BASE, suite), [kind]);

  const openFile = async (file: File | undefined) => {
    if (!file) return;
    try {
      setError(null);
      setLog(await loadLogFromBytes(new Uint8Array(await file.arrayBuffer())));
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
      {view === "board" ? (
        ready && <BoardView load={loadBoard} />
      ) : log ? (
        <Replay log={log} startMs={Number(params.get("t") ?? 0) || 0} />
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
          key={log?.header.params_hash ?? "none"}
          apiBase={API_BASE}
          current={log ? currentRun(log.header) : undefined}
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
