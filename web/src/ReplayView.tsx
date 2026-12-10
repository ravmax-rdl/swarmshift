import { type ReactNode, useCallback, useEffect, useMemo, useState } from "react";
import { PanelHeader } from "@/components/ui/panel";
import { Tabs } from "@/components/ui/tabs";
import { cn } from "@/lib/utils";
import { branchRequest, overrideMinute } from "./branch";
import { Timeline } from "./controls/Timeline";
import { useTheme } from "./design/theme";
import { POLICY_NAME } from "./design/tokens";
import { useLayout } from "./design/viewport";
import { Segmented } from "@/components/ui/segmented";
import { type DragItem, type Focus, farSide } from "./floor/draw";
import { FloorView } from "./floor/FloorView";
import { Legend } from "./floor/Legend";
import { type MapMode, MapToolbar, PaneLabel, PaneStats, SimBadge } from "./floor/MapChrome";
import type { KpiEvent, RunLog } from "./log/types";
import { AisleCapacity } from "./panels/AisleCapacity";
import { AnomalyPanel } from "./panels/AnomalyPanel";
import { BranchPanel, type Proposal } from "./panels/BranchPanel";
import { Dispatcher } from "./panels/Dispatcher";
import { EventFeed } from "./panels/EventFeed";
import { ForecastStrip } from "./panels/ForecastStrip";
import { KpiTiles } from "./panels/KpiTiles";
import { type ModelsManifest } from "./panels/model";
import { ModelsCard } from "./panels/ModelsCard";
import { OverrideCards } from "./panels/OverrideCards";
import { ReasonCard } from "./panels/ReasonCard";
import { formatClock, sharedClock, type Speed } from "./replay/clock";
import {
  aisleQueues,
  aisleRows,
  buildFeed,
  buildHeat,
  type DispatchRow,
  dispatcherRows,
  feedAt,
  skipTo,
  timelineMarks,
} from "./replay/feed";
import { buildFloorState, type FloorState } from "./replay/floorstate";
import { agentCount } from "./replay/label";
import { type AgentState, buildTimeline, type Timeline as RunTimeline } from "./replay/timeline";
import { requestRun, waitForRun } from "./runs";
import type { RunInfo } from "./source";

interface Run {
  log: RunLog;
  timeline: RunTimeline;
  floor: FloorState;
  feed: ReturnType<typeof buildFeed>;
  queues: ReturnType<typeof aisleQueues>;
}

export type InspectorTab = "queue" | "live" | "models" | "branch" | "new";

export interface ReplayProps {
  logs: RunLog[]; // one run, or two side by side on one clock
  startMs: number;
  speed?: Speed;
  autoplay?: boolean;
  focus?: Focus | null; // a box of the floor to frame (director mode)
  selected?: { pane: number; agent: string } | null; // the worker whose reason card opens first
  runs?: RunInfo[]; // runs to split against
  runId?: string; // the first run's id in that list
  overlay?(tMs: number): ReactNode; // over the floors (director callouts)
  apiBase?: string; // set when the run server answers and this run came from it: branching is on
  models?: ModelsManifest | null; // the trained models, for a run that used them
  extra?: { title: string; meta?: string; node: ReactNode }; // a panel to open on (director mode)
  loadRun?(id: string): Promise<RunLog>; // fetches FIFO on the same seed, for the KPI tiles
  newRun?: ReactNode; // the New run form, when the run server answers
  tab?: InspectorTab;
  onTab?(tab: InspectorTab): void;
}

const message = (e: unknown) => (e instanceof Error ? e.message : String(e));
const MARK_BINS = 120;

// The ids of the base runs (no overrides or changed settings) of a scenario and seed.
const baseId = (scenario: string, policy: string, seed: number) => `${scenario}-${policy}-${seed}`;

function kpiSeries(log: RunLog): KpiEvent[] {
  return log.events.filter((e): e is KpiEvent => e.type === "kpi").sort((a, b) => a.t - b.t);
}

// The pane stats under a split pane: idle, blocked, orders on time so far.
function paneStats(run: Run, tMs: number) {
  const k = run.floor.kpiAt(tMs);
  const min = (ms: number | undefined) => (ms === undefined ? "n/a" : `${Math.round(ms / 60_000)} min`);
  const on = k?.orders_on_time;
  const late = k?.orders_late;
  return [
    { label: "Idle", value: min(k?.idle_while_queued_ms) },
    { label: "Blocked", value: min(k?.blocked_ms) },
    { label: "Cut-off", value: on != null && late != null && on + late > 0 ? `${((100 * on) / (on + late)).toFixed(1)}%` : "–" },
  ];
}

// How many agents are in each state now, for the legend.
function stateCounts(timeline: RunTimeline, tMs: number): Map<AgentState, number> {
  const counts = new Map<AgentState, number>();
  for (const id of timeline.agents) {
    if (timeline.absent(id) || timeline.ridingAt(id, tMs)) continue;
    const s = timeline.stateAt(id, tMs);
    counts.set(s, (counts.get(s) ?? 0) + 1);
  }
  return counts;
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
  models = null,
  extra,
  loadRun,
  newRun,
  tab: tabProp,
  onTab,
}: ReplayProps) {
  const theme = useTheme();
  // Wide: dispatcher | floor | inspector. Medium: the dispatcher is the inspector's Queue
  // tab. Narrow: the floor, with the panels as a sheet over it (switched at the bottom).
  const layout = useLayout();
  const narrow = layout === "narrow";
  const [sheet, setSheet] = useState(false);
  const built = useMemo<Run[]>(
    () =>
      logs.map((log) => {
        const timeline = buildTimeline(log);
        const floor = buildFloorState(log, timeline);
        return { log, timeline, floor, feed: buildFeed(log, floor), queues: aisleQueues(log) };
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
  const [follow, setFollow] = useState<string | null>(null);
  // The reason card docks on the half of the map away from the worker, chosen when they are
  // picked, so it doesn't hide them or their way to the task, nor jump about as they move.
  const cardSide = useMemo(() => {
    const run = selected ? built[selected.pane] : undefined;
    if (!selected || !run) return "right" as const;
    const at = run.timeline.positionAt(run.timeline.ridingAt(selected.agent, clock.tMs) ?? selected.agent, clock.tMs);
    return farSide(run.log.header.layout, at.x);
  }, [selected, built, clock]);
  const [view, setView] = useState({ tMs: clock.tMs, playing: clock.playing });
  const sync = useCallback(() => setView({ tMs: clock.tMs, playing: clock.playing }), [clock]);
  useEffect(() => {
    const id = setInterval(sync, 100);
    return () => clearInterval(id);
  }, [sync]);

  const main = built[0]!;
  const split = built.length > 1;
  const header = main.log.header;
  const [mode, setMode] = useState<"map" | "heat">("map");
  const [legend, setLegend] = useState(() => window.innerWidth >= 768);
  const heat = useMemo(
    () => (mode === "heat" ? built.map((r) => buildHeat(r.log.header.layout, r.floor, r.timeline.durationMs)) : null),
    [mode, built],
  );
  const marks = useMemo(() => timelineMarks(main.feed, main.timeline.durationMs, MARK_BINS), [main]);

  // FIFO on the same seed, for the KPI tiles: only beside a base run of another policy.
  const fifoId = baseId(header.run.scenario, "fifo", header.run.seed);
  const isBase = runId === baseId(header.run.scenario, header.run.policy, header.run.seed);
  const wantFifo = !split && isBase && header.run.policy !== "fifo" && runs.some((r) => r.id === fifoId) && loadRun !== undefined;
  const [fifo, setFifo] = useState<KpiEvent[] | null>(null);
  useEffect(() => {
    setFifo(null);
    if (wantFifo) void loadRun!(fifoId).then((log) => setFifo(kpiSeries(log)), () => setFifo(null));
  }, [wantFifo, fifoId, loadRun]);

  // Split: beside FIFO on the same seed, or (for FIFO) Swarmshift; FIFO plays on the left.
  const splitWith = (() => {
    if (!runId) return null;
    const { scenario, policy, seed } = header.run;
    const other = policy === "fifo" ? baseId(scenario, "swarmshift", seed) : fifoId;
    if (runs.some((r) => r.id === other) && other !== runId) return other;
    return runs.find((r) => r.id !== runId && r.scenario === scenario && r.seed === seed)?.id ?? null;
  })();
  const go = (search: string) => {
    window.location.search = search;
  };
  const onMode = (m: MapMode) => {
    const t = Math.round(clock.tMs);
    if (m === "split" && !split && runId && splitWith) {
      const [left, right] = header.run.policy === "fifo" || splitWith !== fifoId ? [runId, splitWith] : [splitWith, runId];
      go(`?run=${encodeURIComponent(left)}&vs=${encodeURIComponent(right)}&t=${t}`);
    } else if (m !== "split" && split && runId) {
      go(`?run=${encodeURIComponent(runId)}&t=${t}`);
    } else if (m !== "split") {
      setMode(m);
    }
  };

  // Branching from the paused moment.
  const canBranch = apiBase !== undefined && runId !== undefined && !split;
  const [proposal, setProposal] = useState<Proposal | null>(null);
  const [branchStatus, setBranchStatus] = useState<string | null>(null);
  const [branchError, setBranchError] = useState<string | null>(null);
  const refused = (() => {
    const req = branchRequest(header, {});
    return "refused" in req ? req.refused : null;
  })();
  const propose = (item: DragItem, target: string) => {
    if (!canBranch || refused || clock.playing) return;
    const visible = item.kind === "task" ? (main.floor.tasks.get(item.id)?.visible ?? Infinity) : -Infinity;
    const { clock: t, atMs } = overrideMinute(header.shift_start, clock.tMs, visible);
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
    setTab("branch");
    setSheet(true);
  };
  const confirm = async () => {
    if (!proposal || apiBase === undefined || runId === undefined) return; // "" is the same-origin API
    const req = branchRequest(header, proposal.override);
    if ("refused" in req) return;
    setBranchError(null);
    setBranchStatus("Queued: waiting for the server");
    try {
      const job = await requestRun(apiBase, req);
      setBranchStatus(`Simulating the rest of the shift from ${proposal.override.t}`);
      const branchId = job.status === "done" ? job.run_id : await waitForRun(apiBase, job.id);
      go(`?run=${encodeURIComponent(runId)}&vs=${encodeURIComponent(branchId)}&t=${proposal.atMs}`);
    } catch (e) {
      setBranchStatus(null);
      setBranchError(message(e)); // the floor keeps playing; the proposal stays to retry or cancel
    }
  };

  // The inspector's tabs: only the ones this run has something for.
  const hasModels = built.some((r) => r.floor.forecasts.length > 0 || r.floor.flags.length > 0) || models !== null || extra !== undefined;
  const overrides = built.some((r) => r.floor.overrides.length > 0);
  const queueTab = layout !== "wide" && !split;
  const tabs: { value: InspectorTab; label: string }[] = [
    ...(queueTab ? [{ value: "queue" as const, label: "Queue" }] : []),
    ...(split ? [] : [{ value: "live" as const, label: "Live" }]),
    ...(hasModels && !split ? [{ value: "models" as const, label: "Models" }] : []),
    ...(canBranch || overrides || split ? [{ value: "branch" as const, label: canBranch ? "Branch" : "Overrides" }] : []),
    ...(newRun ? [{ value: "new" as const, label: "New run" }] : []),
  ];
  const [tabState, setTabState] = useState<InspectorTab>(extra ? "models" : split ? "branch" : "live");
  const setTab = (t: InspectorTab) => (onTab ? onTab(t) : setTabState(t));
  const wanted = tabProp ?? tabState;
  const tab = tabs.some((t) => t.value === wanted) ? wanted : (tabs.find((t) => t.value !== "queue")?.value ?? "live");
  // A tab asked for from outside (Run simulation) opens the sheet on a phone.
  useEffect(() => {
    if (tabProp) setSheet(true);
  }, [tabProp]);

  const picked = (pane: number) => (selected?.pane === pane ? selected.agent : null);
  const pick = (pane: number) => (agent: string | null) => {
    setSelected(agent ? { pane, agent } : null);
    if (agent !== follow) setFollow(null);
    if (agent) setSheet(false); // on a phone, show the worker and their reason card
  };
  const openTask = (task: string) => {
    const row = document.querySelector<HTMLElement>(`[data-testid="dispatch-${task}"]`);
    row?.scrollIntoView({ block: "nearest", behavior: "smooth" });
    row?.focus();
  };

  const floorOf = (run: Run, pane: number) => (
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
      theme={theme}
      heat={heat?.[pane] ?? null}
      follow={selected?.pane === pane ? follow : null}
      inset={{ top: split ? 40 : 52, bottom: legend ? (split ? 92 : 104) : 8 }}
      className="absolute inset-0"
    />
  );
  const reasonOf = (run: Run, pane: number) => {
    const agent = picked(pane);
    if (!agent) return null;
    return (
      <ReasonCard
        agents={run.log.header.agents}
        shiftStart={run.log.header.shift_start}
        floor={run.floor}
        timeline={run.timeline}
        agent={agent}
        tMs={view.tMs}
        following={follow === agent}
        onClose={() => pick(pane)(null)}
        onFollow={() => setFollow(follow === agent ? null : agent)}
        onOpenTask={openTask}
        className={cn(
          "absolute top-14 right-3 left-3 z-10 max-h-[calc(100%-4.5rem)] w-auto overflow-y-auto sm:w-80",
          cardSide === "right" ? "sm:left-auto md:right-4" : "sm:right-auto md:left-4",
        )}
      />
    );
  };
  const toolbar = (
    <MapToolbar
      mode={split ? "split" : mode}
      canSplit={splitWith !== null}
      legend={legend}
      onMode={onMode}
      onLegend={() => setLegend(!legend)}
      onBranch={
        canBranch && !refused
          ? () => {
              clock.playing = false;
              sync();
              setTab("branch");
            }
          : undefined
      }
    />
  );

  // The dispatcher's rows, with the selected worker's current task pinned on top.
  const rail = (() => {
    const rows = dispatcherRows(main.floor, view.tMs);
    const who = picked(0);
    const call = who ? main.floor.assignAt(who, view.tMs) : null;
    const task = call ? main.floor.tasks.get(call.task) : undefined;
    if (task && !rows.assigned.some((r) => r.task.id === task.id)) {
      const pinned: DispatchRow = { task, agent: who, p: call!.scores[`P.${task.cls}`] ?? null, ageMs: call!.t - task.visible };
      rows.assigned.unshift(pinned);
    }
    return rows;
  })();

  const pausedAt = formatClock(header.shift_start, view.tMs).slice(0, 5);
  const inspector = (
    <aside
      aria-label="Inspector"
      className={cn(
        "flex shrink-0 flex-col bg-page",
        narrow ? "absolute inset-0 z-20 w-full" : "w-80 border-l border-line",
        narrow && !sheet && "hidden",
      )}
      data-testid="inspector"
    >
      <Tabs label="Inspector" value={tab} tabs={tabs} onChange={setTab} />
      <div className="min-h-0 flex-1 overflow-y-auto">
        {tab === "queue" && (
          <Dispatcher
            assigned={rail.assigned}
            waiting={rail.waiting}
            selected={picked(0)}
            draggable={canBranch && !refused && !view.playing}
            onPick={pick(0)}
            className="w-full border-r-0"
          />
        )}
        {tab === "live" && (
          <>
            <PanelHeader
              title="Run KPIs"
              meta={fifo ? "vs FIFO · same seed" : header.run.policy === "fifo" ? "FIFO, the baseline" : "no FIFO run to compare"}
            />
            <KpiTiles series={main.floor.kpiSeries} fifo={fifo} policy={header.run.policy} durationMs={main.timeline.durationMs} tMs={view.tMs} />
            <PanelHeader title="Aisle capacity" meta={`cap ${main.floor.kStar}`} />
            <AisleCapacity
              rows={aisleRows(header.layout, main.floor, main.timeline, main.queues, view.tMs, 6)}
              kStar={main.floor.kStar}
            />
            <PanelHeader title="Events" meta={view.playing ? "live" : "paused"} />
            <EventFeed items={feedAt(main.feed, view.tMs, 30)} shiftStart={header.shift_start} onPick={pick(0)} />
          </>
        )}
        {tab === "models" && (
          <>
            {extra && (
              <>
                <PanelHeader title={extra.title} meta={extra.meta} />
                {extra.node}
              </>
            )}
            {main.floor.forecasts.length > 0 && (
              <>
                <PanelHeader title="Forecast" meta="next 30 min / last 30" />
                <ForecastStrip forecasts={main.floor.forecasts} tMs={view.tMs} />
              </>
            )}
            {main.floor.flags.length > 0 && (
              <>
                <PanelHeader title="Flagged scans" meta={`${main.floor.flagsAt(view.tMs).length} so far`} />
                <AnomalyPanel flags={main.floor.flagsAt(view.tMs)} shiftStart={header.shift_start} />
              </>
            )}
            {models && !extra && (
              <>
                <PanelHeader title="Models" meta="kept by the ablation" />
                <ModelsCard models={models} />
              </>
            )}
          </>
        )}
        {tab === "branch" && (
          <>
            {canBranch && (
              <>
                <PanelHeader title="Try another call" meta={view.playing ? "playing" : `paused ${pausedAt}`} />
                <BranchPanel
                  agents={header.agents}
                  layout={header.layout}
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
              </>
            )}
            {split && !canBranch && (
              <p className="border-b border-line px-4 py-3 type-body-13 text-fg-secondary">
                Branch from one run: open it alone, pause, and try another call.
              </p>
            )}
            {built.map((run, pane) => (
              <div key={pane}>
                <PanelHeader
                  title={split ? `Overrides · ${POLICY_NAME[run.log.header.run.policy] ?? run.log.header.run.policy}` : "Supervisor overrides"}
                  meta={String(run.floor.overrides.length)}
                />
                <OverrideCards overrides={run.floor.overrides} tMs={view.tMs} />
              </div>
            ))}
          </>
        )}
        {tab === "new" && newRun && (
          <>
            <PanelHeader title="New run" meta="hosted server" />
            {newRun}
            {main.floor.forecasts.length > 0 && (
              <>
                <PanelHeader title="Forecast" meta="next 30 min / last 30" />
                <ForecastStrip forecasts={main.floor.forecasts} tMs={view.tMs} />
              </>
            )}
          </>
        )}
      </div>
    </aside>
  );

  return (
    <section className="flex min-h-0 flex-1 flex-col" data-testid={split ? "split" : "replay"}>
      <div className="relative flex min-h-0 flex-1">
        {!split && layout === "wide" && (
          <Dispatcher
            assigned={rail.assigned}
            waiting={rail.waiting}
            selected={picked(0)}
            draggable={canBranch && !refused && !view.playing}
            onPick={pick(0)}
          />
        )}
        {split ? (
          <div className="relative grid min-w-0 flex-1 grid-cols-1 grid-rows-2 divide-y divide-line md:grid-cols-2 md:grid-rows-1 md:divide-x md:divide-y-0">
            {built.map((run, pane) => (
              <div key={pane} className="flex min-h-0 min-w-0 flex-col gap-2 p-2 md:gap-2.5 md:p-3" data-testid={`pane-${pane}`}>
                <PaneLabel log={run.log} className="self-start" />
                <div className="relative min-h-0 flex-1 overflow-hidden rounded-md border border-line-subtle bg-subtle">
                  {floorOf(run, pane)}
                  <div className="absolute top-3 left-3">{toolbar}</div>
                  {reasonOf(run, pane)}
                  {legend && (
                    <Legend
                      kStar={String(run.floor.kStar)}
                      counts={stateCounts(run.timeline, view.tMs)}
                      heat={mode === "heat"}
                      compact
                      className="absolute bottom-3 left-3 max-w-[calc(100%-1.5rem)]"
                    />
                  )}
                </div>
                <PaneStats stats={paneStats(run, view.tMs)} />
              </div>
            ))}
            {overlay && <div className="pointer-events-none absolute inset-x-0 bottom-24 flex justify-center px-6">{overlay(view.tMs)}</div>}
          </div>
        ) : (
          <div className="relative min-w-0 flex-1 overflow-hidden bg-subtle" data-testid="map">
            {floorOf(main, 0)}
            <div className="absolute top-3 left-3 md:top-4 md:left-4">{toolbar}</div>
            <SimBadge log={main.log} className="absolute top-5 right-4 hidden max-w-[calc(100%-22rem)] truncate lg:inline-flex" />
            {reasonOf(main, 0)}
            {legend && (
              <Legend
                kStar={String(main.floor.kStar)}
                counts={stateCounts(main.timeline, view.tMs)}
                agentCount={agentCount(main.timeline)}
                heat={mode === "heat"}
                flags={main.floor.flags.length > 0}
                className={cn("absolute bottom-3 left-3 max-w-[calc(100%-1.5rem)] md:bottom-4 md:left-4 md:max-w-[calc(100%-2rem)]", overlay && "md:max-w-[28rem]")}
              />
            )}
            {overlay && <div className="pointer-events-none absolute inset-x-0 bottom-4 flex justify-end px-4">{overlay(view.tMs)}</div>}
          </div>
        )}
        {inspector}
      </div>
      {narrow && (
        <div className="flex shrink-0 justify-center border-t border-line bg-page px-3 py-2">
          <Segmented
            label="Show"
            value={sheet ? "panels" : "floor"}
            segments={[
              { value: "floor", label: split ? "Floors" : "Floor" },
              { value: "panels", label: "Panels" },
            ]}
            onChange={(v) => setSheet(v === "panels")}
            className="w-full [&>button]:flex-1"
          />
        </div>
      )}
      <Timeline
        clock={clock}
        shiftStart={header.shift_start}
        playing={view.playing}
        tMs={view.tMs}
        marks={marks}
        onChange={sync}
        onSkip={(direction) => {
          const t = skipTo(main.feed, clock.tMs, direction);
          if (t !== null) {
            clock.seek(t);
            sync();
          }
        }}
      />
    </section>
  );
}
