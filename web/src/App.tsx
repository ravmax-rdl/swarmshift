import { useEffect, useMemo, useState } from "react";
import { FloorView } from "./floor/FloorView";
import { Playback } from "./controls/Playback";
import { RunForm } from "./controls/RunForm";
import { loadLogFromBytes, loadLogFromUrl } from "./log/load";
import type { RunLog } from "./log/types";
import { formatClock, PlaybackClock } from "./replay/clock";
import { buildTimeline } from "./replay/timeline";
import { waitForApi } from "./runs";
import { type RunInfo, resolveSource } from "./source";
import "./app.css";

export const API_BASE: string = import.meta.env.VITE_API_BASE ?? "";
const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

// up: the API answers, so new runs can be asked for. waking: a hosted API is configured but
// asleep; saved runs play while the viewer keeps asking. down: it never answered.
type ApiState = "none" | "up" | "waking" | "down";

function Replay({ log, startMs }: { log: RunLog; startMs: number }) {
  const timeline = useMemo(() => buildTimeline(log), [log]);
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
  const orders = params != null && params.orders_pct !== 100 ? ` · orders ${params.orders_pct}%` : "";
  return (
    <section className="replay">
      <header>
        <span data-testid="run-label">
          {run.scenario} · {run.policy} · seed {run.seed}
          {orders}
        </span>
        <span data-testid="agent-count">{timeline.agents.length} agents</span>
        <span data-testid="clock">{formatClock(log.header.shift_start, view.tMs)}</span>
      </header>
      <FloorView layout={log.header.layout} timeline={timeline} clock={clock} />
      <Playback clock={clock} playing={view.playing} tMs={view.tMs} onChange={sync} />
    </section>
  );
}

export function App() {
  const params = useMemo(() => new URLSearchParams(window.location.search), []);
  const [log, setLog] = useState<RunLog | null>(null);
  const [runs, setRuns] = useState<RunInfo[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  const [api, setApi] = useState<ApiState>("none");

  useEffect(() => {
    resolveSource(params, API_BASE)
      .then(async (source) => {
        setRuns(source.runs);
        if (source.kind === "api") setApi("up");
        else if (API_BASE) {
          setApi("waking");
          void waitForApi(API_BASE).then((up) => setApi(up ? "up" : "down"));
        }
        if (source.logUrl) setLog(await loadLogFromUrl(source.logUrl));
      })
      .catch((e) => setError(message(e)))
      .finally(() => setReady(true));
  }, [params]);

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
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault();
        void openFile(e.dataTransfer.files[0]);
      }}
    >
      <h1>
        <img src="./logo.svg" alt="Swarmshift" height={20} />
      </h1>
      {error && (
        <p className="error" data-testid="error">
          {error}
        </p>
      )}
      {log ? (
        <Replay log={log} startMs={Number(params.get("t") ?? 0) || 0} />
      ) : (
        ready && (
          <label className="open">
            Drop a run log here, or choose one:{" "}
            <input type="file" accept=".gz,.json" onChange={(e) => void openFile(e.target.files?.[0])} />
          </label>
        )
      )}
      {api === "up" && (
        <RunForm
          key={log?.header.params_hash ?? "none"}
          apiBase={API_BASE}
          current={log ? { ...log.header.run, orders_pct: log.header.params?.orders_pct ?? 100 } : undefined}
        />
      )}
      {api === "waking" && (
        <p className="note" data-testid="api-waking">
          Waking the run server. Saved runs play meanwhile, and the form for new runs appears here once it
          answers.
        </p>
      )}
      {api === "down" && <p className="note">The run server isn't answering, so only saved runs can play.</p>}
      {runs.length > 1 && (
        <nav className="runs">
          {runs.map((r) => (
            <a key={r.id} href={`?run=${encodeURIComponent(r.id)}`}>
              {r.id}
            </a>
          ))}
        </nav>
      )}
    </main>
  );
}
