import { useEffect, useMemo, useState } from "react";
import { FloorView } from "./floor/FloorView";
import { Playback } from "./controls/Playback";
import { loadLogFromBytes, loadLogFromUrl } from "./log/load";
import type { RunLog } from "./log/types";
import { formatClock, PlaybackClock } from "./replay/clock";
import { buildTimeline } from "./replay/timeline";
import { type RunInfo, resolveSource } from "./source";
import "./app.css";

export const API_BASE: string = import.meta.env.VITE_API_BASE ?? "";
const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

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
  const { run } = log.header;
  return (
    <section className="replay">
      <header>
        <span>
          {run.scenario} · {run.policy} · seed {run.seed}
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

  useEffect(() => {
    resolveSource(params, API_BASE)
      .then(async (source) => {
        setRuns(source.runs);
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
      <h1>Swarmshift</h1>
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
