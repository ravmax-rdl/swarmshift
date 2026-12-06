import { type ReactNode, useEffect, useMemo, useState } from "react";
import { branchRequest, overrideMinute } from "./branch";
import { Playback } from "./controls/Playback";
import type { DragItem, Focus } from "./floor/draw";
import { FloorView } from "./floor/FloorView";
import { Legend } from "./floor/Legend";
import type { RunLog } from "./log/types";
import { AnomalyPanel } from "./panels/AnomalyPanel";
import { ForecastStrip } from "./panels/ForecastStrip";
import { KpiStrip } from "./panels/KpiStrip";
import { BranchPanel, type Proposal } from "./panels/BranchPanel";
import { OverrideCards } from "./panels/OverrideCards";
import { ReasonCard } from "./panels/ReasonCard";
import { formatClock, sharedClock, type Speed } from "./replay/clock";
import { buildFloorState, type FloorState } from "./replay/floorstate";
import { agentCount, runNotes } from "./replay/label";
import { buildTimeline, type Timeline } from "./replay/timeline";
import { requestRun, waitForRun } from "./runs";
import type { RunInfo } from "./source";

interface Run {
  log: RunLog;
  timeline: Timeline;
  floor: FloorState;
}

export interface ReplayProps {
  logs: RunLog[]; // one run, or two side by side on one clock
  startMs: number;
  speed?: Speed;
  autoplay?: boolean;
  focus?: Focus | null; // a box of the floor to frame (director mode)
  selected?: { pane: number; agent: string } | null; // the worker whose reason card opens first
  runs?: RunInfo[]; // runs to offer for side-by-side comparison
  runId?: string; // the first run's id in that list
  overlay?(tMs: number): ReactNode; // shown above the floors (director callouts)
  apiBase?: string; // set when the run server answers and this run came from it: branching is on
  aside?: ReactNode; // a card below the panels (director mode: the models or flow card)
}

const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

function RunLabel({ run }: { run: Run }) {
  const { run: spec, params } = run.log.header;
  return (
    <span data-testid="run-label">
      {spec.scenario} · {spec.policy} · seed {spec.seed}
      {runNotes(params)}
    </span>
  );
}

export function ReplayView({
  logs,
  startMs,
  speed,
  autoplay = false,
  focus = null,
  selected: first = null,
  runs = [],
  runId,
  overlay,
  apiBase,
  aside,
}: ReplayProps) {
  const built = useMemo(
    () =>
      logs.map((log) => {
        const timeline = buildTimeline(log);
        return { log, timeline, floor: buildFloorState(log, timeline) };
      }),
    [logs],
  );
  const clock = useMemo(() => {
    const c = sharedClock(built.map((r) => r.timeline.durationMs));
    c.seek(startMs);
    if (speed) c.speed = speed;
    c.playing = autoplay;
    return c;
  }, [built, startMs, speed, autoplay]);
  const [selected, setSelected] = useState(first);
  useEffect(() => setSelected(first), [first]);
  const [view, setView] = useState({ tMs: clock.tMs, playing: clock.playing });
  const sync = () => setView({ tMs: clock.tMs, playing: clock.playing });
  useEffect(() => {
    const id = setInterval(() => setView({ tMs: clock.tMs, playing: clock.playing }), 100);
    return () => clearInterval(id);
  }, [clock]);

  const main = built[0]!;
  const split = built.length > 1;
  const canBranch = apiBase !== undefined && runId !== undefined && !split;
  const [proposal, setProposal] = useState<Proposal | null>(null);
  const [branchStatus, setBranchStatus] = useState<string | null>(null);
  const [branchError, setBranchError] = useState<string | null>(null);
  const refused = (() => {
    const req = branchRequest(main.log.header, {});
    return "refused" in req ? req.refused : null;
  })();
  const propose = (item: DragItem, target: string) => {
    if (!canBranch || refused || clock.playing) return;
    const { shift_start: start } = main.log.header;
    const visible = item.kind === "task" ? (main.floor.tasks.get(item.id)?.visible ?? Infinity) : -Infinity;
    const { clock: t, atMs } = overrideMinute(start, clock.tMs, visible);
    if (atMs >= main.timeline.durationMs) {
      setBranchError("The shift ends before that minute.");
      return;
    }
    setBranchError(null);
    setProposal({
      override:
        item.kind === "task"
          ? { t, type: "reassign", task: item.id, worker: target }
          : { t, type: "send_vehicle", vehicle: item.id, to: target },
      atMs,
    });
  };
  const confirm = async () => {
    if (!proposal || apiBase === undefined || runId === undefined) return; // "" is the same-origin API
    const req = branchRequest(main.log.header, proposal.override);
    if ("refused" in req) return;
    setBranchError(null);
    setBranchStatus("Queued");
    try {
      const job = await requestRun(apiBase, req);
      setBranchStatus("Simulating the rest of the shift");
      const branchId = job.status === "done" ? job.run_id : await waitForRun(apiBase, job.id);
      window.location.search = `?run=${encodeURIComponent(runId)}&vs=${encodeURIComponent(branchId)}&t=${proposal.atMs}`;
    } catch (e) {
      setBranchStatus(null);
      setBranchError(message(e)); // the floor keeps playing; the proposal stays to retry or cancel
    }
  };
  const picked = (pane: number) => (selected?.pane === pane ? selected.agent : null);
  const pick = (pane: number) => (agent: string | null) => setSelected(agent ? { pane, agent } : null);
  const floorOf = (run: Run, pane: number, className?: string) => (
    <FloorView
      layout={run.log.header.layout}
      shiftStart={run.log.header.shift_start}
      timeline={run.timeline}
      floor={run.floor}
      clock={clock}
      drivesClock={pane === 0}
      selected={picked(pane)}
      onSelect={pick(pane)}
      focus={focus}
      onDropItem={canBranch && pane === 0 ? propose : undefined}
      className={className}
    />
  );
  const panels = (run: Run, pane: number) => (
    <>
      <ReasonCard
        agents={run.log.header.agents}
        shiftStart={run.log.header.shift_start}
        floor={run.floor}
        timeline={run.timeline}
        agent={picked(pane)}
        tMs={view.tMs}
        onPick={pick(pane)}
      />
      {run.floor.flags.length > 0 && (
        <AnomalyPanel flags={run.floor.flagsAt(view.tMs)} shiftStart={run.log.header.shift_start} />
      )}
      <OverrideCards overrides={run.floor.overrides} tMs={view.tMs} />
    </>
  );
  const forecastStrip = (run: Run) =>
    run.floor.forecasts.length > 0 && (
      <ForecastStrip
        forecasts={run.floor.forecasts}
        durationMs={run.timeline.durationMs}
        tMs={view.tMs}
        shiftStart={run.log.header.shift_start}
      />
    );
  const flagged = built.some((r) => r.floor.flags.length > 0);
  const kStars = [...new Set(built.map((r) => r.floor.kStar))];
  const others = runs.filter((r) => r.id !== runId);

  return (
    <section data-testid={split ? "split" : "replay"}>
      <header className="mb-2 flex items-center justify-between gap-6 text-foreground">
        {split ? <span>Two runs, one clock</span> : <RunLabel run={main} />}
        {!split && <span data-testid="agent-count">{agentCount(main.timeline)}</span>}
        <span className="flex items-center gap-3">
          {!split && runId && others.length > 0 && (
            <select
              aria-label="Compare with"
              value=""
              onChange={(e) => {
                if (e.target.value)
                  window.location.search = `?run=${encodeURIComponent(runId)}&vs=${encodeURIComponent(e.target.value)}&t=${Math.round(clock.tMs)}`;
              }}
            >
              <option value="">Compare with…</option>
              {others.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.id}
                </option>
              ))}
            </select>
          )}
          {split && runId && (
            <a
              className="text-xs text-muted-foreground hover:text-foreground"
              href={`?run=${encodeURIComponent(runId)}&t=${Math.round(view.tMs)}`}
            >
              One run
            </a>
          )}
          <span data-testid="clock">{formatClock(main.log.header.shift_start, view.tMs)}</span>
        </span>
      </header>
      {overlay?.(view.tMs)}
      {split ? (
        <>
          <div className="grid gap-3 md:grid-cols-2">
            {built.map((run, pane) => (
              <div key={pane} className="flex min-w-0 flex-col gap-2" data-testid={`pane-${pane}`}>
                <div className="flex justify-between text-xs text-foreground">
                  <RunLabel run={run} />
                  <span data-testid="agent-count">{agentCount(run.timeline)}</span>
                </div>
                <KpiStrip series={run.floor.kpiSeries} durationMs={run.timeline.durationMs} tMs={view.tMs} />
                {forecastStrip(run)}
                {floorOf(run, pane, "h-[460px] w-full overflow-hidden rounded-2xl border border-border")}
              </div>
            ))}
          </div>
          <Playback clock={clock} playing={view.playing} tMs={view.tMs} onChange={sync} />
          <Legend kStar={kStars.join(" / ")} flags={flagged} />
          <div className="mt-3 grid gap-3 md:grid-cols-2">
            {built.map((run, pane) => (
              <div key={pane} className="flex min-w-0 flex-col gap-3">
                {panels(run, pane)}
              </div>
            ))}
          </div>
        </>
      ) : (
        <>
          <KpiStrip series={main.floor.kpiSeries} durationMs={main.timeline.durationMs} tMs={view.tMs} />
          <div className="mt-3">{forecastStrip(main)}</div>
          <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_340px]">
            <div>
              {floorOf(main, 0)}
              <Playback clock={clock} playing={view.playing} tMs={view.tMs} onChange={sync} />
              <Legend kStar={String(main.floor.kStar)} flags={flagged} />
            </div>
            <aside className="flex flex-col gap-3">
              {aside}
              {panels(main, 0)}
              {canBranch && (
                <BranchPanel
                  agents={main.log.header.agents}
                  layout={main.log.header.layout}
                  floor={main.floor}
                  tMs={view.tMs}
                  playing={view.playing}
                  refused={refused}
                  proposal={proposal}
                  status={branchStatus}
                  error={branchError}
                  onPropose={propose}
                  onConfirm={() => void confirm()}
                  onCancel={() => {
                    setProposal(null);
                    setBranchError(null);
                  }}
                />
              )}
            </aside>
          </div>
        </>
      )}
    </section>
  );
}
