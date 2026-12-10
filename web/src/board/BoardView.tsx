import { useEffect, useMemo, useState } from "react";
import { Badge, Chip } from "@/components/ui/badge";
import { PanelHeader } from "@/components/ui/panel";
import { Segmented } from "@/components/ui/segmented";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { cn } from "@/lib/utils";
import { POLICY_NAME } from "../design/tokens";
import type { GridSummary, Target } from "../grid/types";
import type { ModelsManifest } from "../panels/model";
import { FlowCard } from "../panels/FlowCard";
import { ModelsCard } from "../panels/ModelsCard";
import { DotPlot } from "./DotPlot";
import {
  ALL_VARIANTS,
  boardRows,
  boardViews,
  comparedMetrics,
  formatChange,
  formatStat,
  isBetter,
  seedChanges,
  seedPoints,
  shortLabel,
  TARGET_SCENARIO,
  variantLabel,
} from "./model";

interface Props {
  // Loads a suite's summary; null when the suite has none.
  load(suite: string): Promise<GridSummary | null>;
  loadModels?(): Promise<ModelsManifest | null>; // the inspector's models, when given
  scenario?: string; // the scenario shown first (peak if there is one)
  metric?: string; // the KPI plotted first
  hasRun?(id: string): boolean; // whether a run's log is here to replay; all, if not given
}

const SUITES = [
  { id: "main", name: "Main grid" },
  { id: "sensitivity", name: "Sensitivity" },
  { id: "ablation", name: "Ablation" },
];
const POLICY_ORDER = ["fifo", "greedy", "hungarian", "swarmshift"];

// Figma's Board row seed plot: each seed's change against FIFO, better to the left of FIFO's
// tick, with the goal as a dashed tick.
function SeedPlot({ summary, target }: { summary: GridSummary; target: Target }) {
  const lower = summary.metrics[target.metric]?.better !== "higher";
  const seeds = seedChanges(summary, target.metric);
  // Better is left: a fall for a lower-is-better KPI, a rise for on-time.
  const lean = (change: number) => (lower ? change : -change);
  const goal = lean(target.goal);
  const reach = Math.max(1e-9, ...seeds.map((s) => Math.abs(lean(s.change))), Math.abs(goal)) * 1.15;
  const at = (v: number) => `${50 + (v / reach) * 50}%`;
  return (
    <div
      className="relative h-4 w-56 shrink-0"
      role="img"
      aria-label={`${target.label}: ${seeds.filter((s) => s.better).length} of ${seeds.length} seeds better than FIFO`}
    >
      <span className="absolute inset-x-0 top-1/2 h-px bg-line-subtle" />
      <span className="absolute top-0 h-4 w-px bg-line-strong" style={{ left: "50%" }} title="FIFO on the same seed" />
      <span className="absolute top-0.5 h-3 border-l border-dashed border-accent-line" style={{ left: at(goal) }} title="the goal" />
      {seeds.map((s) => (
        <span
          key={s.seed}
          className={cn("absolute top-1/2 size-1.5 -translate-x-1/2 -translate-y-1/2 rounded-full", s.better ? "bg-accent" : "bg-viz-agent-idle")}
          style={{ left: at(lean(s.change)) }}
          title={`seed ${s.seed}: ${formatChange({ change: s.change, unit: target.unit })}`}
        />
      ))}
    </div>
  );
}

// Figma's Board rows: the four Round 2 targets, Swarmshift against FIFO on peak.
function Targets({ summary }: { summary: GridSummary }) {
  return (
    <div className="flex max-w-[760px] flex-col">
      <div className="flex items-center gap-3 px-3 py-2 type-mono-12 text-fg-tertiary">
        <span className="w-52 shrink-0">KPI</span>
        <span className="w-16 shrink-0">Goal</span>
        <span className="w-20 shrink-0">Measured</span>
        <span className="w-16 shrink-0">Met</span>
        <span className="w-56 shrink-0">Seeds against FIFO</span>
        <span className="flex-1 text-right">Better</span>
      </div>
      {summary.targets.map((t) => (
        <div key={t.metric} className="flex items-center gap-3 border-b border-line-subtle px-3 py-2.5" data-testid={`target-${t.metric}`}>
          <span className="w-52 shrink-0 type-label-13 text-fg">{t.label}</span>
          <span className="w-16 shrink-0 whitespace-nowrap type-mono-13 text-fg-secondary">{formatChange({ change: t.goal, unit: t.unit })}</span>
          <span className={cn("w-20 shrink-0 whitespace-nowrap type-mono-13", t.met ? "text-fg-accent" : "text-fg")}>{formatChange(t)}</span>
          <span className="w-16 shrink-0">
            {t.met === null ? <Chip>n/a</Chip> : <Chip tone={t.met ? "success" : "neutral"}>{t.met ? "Met" : "Not met"}</Chip>}
          </span>
          <SeedPlot summary={summary} target={t} />
          <span className="flex-1 text-right type-mono-13 text-fg">
            {t.better_seeds}/{t.seeds}
          </span>
        </div>
      ))}
    </div>
  );
}

// A policy's pane label, linking to its seed-0 replay when that run is here.
function PolicyLink({ policy, scenario, href }: { policy: string; scenario: string; href: string | null }) {
  const body = (
    <>
      <span className="size-2.5 shrink-0 rounded-[2px]" style={{ background: `var(--ss-viz-policy-${policy}, var(--ss-viz-series-2))` }} />
      <span className="type-label-13 text-fg">{POLICY_NAME[policy] ?? policy}</span>
      <span className="type-mono-12 text-fg-tertiary">{scenario} · seed 0</span>
    </>
  );
  const cls = "inline-flex items-center gap-2 rounded-sm border border-line-subtle bg-raised py-1.5 pr-3 pl-2.5";
  return href ? (
    <a href={href} className={cn(cls, "outline-none hover:border-line-strong focus-visible:shadow-focus")} title="Replay this run">
      {body}
    </a>
  ) : (
    <span className={cls}>{body}</span>
  );
}

// The KPI board (Figma: Viewer v2 / KPI board): the four targets first, then the grid's
// figures per scenario and policy, each against FIFO, from summary.json. Every figure is
// from the simulation, and the board says so first. The inspector holds the models.
export function BoardView({ load, loadModels, scenario = TARGET_SCENARIO, metric: firstMetric, hasRun = () => true }: Props) {
  const [suite, setSuite] = useState("main");
  const [summaries, setSummaries] = useState<Record<string, GridSummary | null | undefined>>({});
  const [view, setView] = useState<string | null>(null);
  const [metric, setMetric] = useState<string | null>(firstMetric ?? null);
  const [models, setModels] = useState<ModelsManifest | null>(null);

  useEffect(() => {
    for (const s of SUITES) void load(s.id).then((found) => setSummaries((had) => ({ ...had, [s.id]: found })));
  }, [load]);
  useEffect(() => {
    if (loadModels) void loadModels().then(setModels);
  }, [loadModels]);

  const summary = summaries[suite];
  const views = useMemo(() => (summary ? boardViews(summary) : []), [summary]);
  const key = (v: { scenario: string; variant: string }) => `${v.scenario}/${v.variant}`;
  const current = views.find((v) => key(v) === view) ?? views.find((v) => v.scenario === scenario) ?? views[0];

  if (summary === undefined)
    return (
      <p className="p-10 type-body-13 text-fg-secondary" data-testid="board-loading">
        Loading the grid summary…
      </p>
    );
  if (summary === null || !current) {
    return (
      <div className="p-10" data-testid="board-empty">
        <h2 className="type-heading-20 text-fg">There is no grid summary here yet</h2>
        <p className="mt-2 type-body-13 text-fg-secondary">
          Run <code className="type-mono-12 text-fg">swarmshift grid --runs &lt;folder&gt;</code> to make one: it writes{" "}
          <code className="type-mono-12">summary.json</code> next to the runs the viewer plays.
        </p>
      </div>
    );
  }

  const metrics = comparedMetrics(summary);
  const chosen = metric && metrics.includes(metric) ? metric : (metrics[0] ?? "");
  const rows = boardRows(summary, current.scenario, current.variant);
  const policies = rows.map((r) => r.label);
  const ticks = Object.fromEntries(rows.map((r) => [r.label, shortLabel(r, suite)]));
  // The accent goes to Swarmshift, and in the ablation to Swarmshift with every model.
  const focusRow = rows.find((r) => r.policy === "swarmshift" && r.variant === "base")?.label ?? "swarmshift";
  const info = summary.metrics[chosen];
  const targets = suite === "main" && summary.targets.length > 0;
  const seeds = new Set(summary.runs.filter((r) => r.scenario === TARGET_SCENARIO).map((r) => r.seed)).size;
  const legendScenario = targets ? TARGET_SCENARIO : current.scenario;
  const legendPolicies = [...new Set(summary.runs.filter((r) => r.scenario === legendScenario).map((r) => r.policy))].sort(
    (a, b) => POLICY_ORDER.indexOf(a) - POLICY_ORDER.indexOf(b),
  );
  // The view's name: the scenario, and the variant unless the view shows every one.
  const viewName = (v: { scenario: string; variant: string }) =>
    [v.scenario, v.variant === ALL_VARIANTS ? "" : variantLabel(v.variant, suite)].filter(Boolean).join(" · ");

  return (
    // Under lg the models drop below the figures and the page scrolls as one.
    <div className="flex min-h-0 flex-1 flex-col overflow-y-auto lg:flex-row lg:overflow-hidden" data-testid="board">
      <div className="min-w-0 flex-1 px-4 py-6 md:px-10 md:py-8 lg:overflow-y-auto">
        <div className="flex max-w-[1040px] flex-col gap-4">
          <div className="flex items-start justify-between gap-4">
            <h2 className="type-heading-20 text-fg md:type-heading-24">
              {targets ? "Swarmshift against FIFO on peak: the targets" : "Every policy against FIFO"}
            </h2>
            {seeds > 0 && <Badge tone="outline">{seeds} test seeds</Badge>}
          </div>
          <p className="type-body-13 text-fg-secondary" data-testid="board-label">
            {targets && "Each dot is one test seed. Left of the line is better than FIFO; the dashed tick is the goal. "}
            {summary.label}
          </p>
          <div className="flex flex-wrap gap-2">
            {legendPolicies.map((p) => {
              const id = `${legendScenario}-${p}-0`;
              return <PolicyLink key={p} policy={p} scenario={legendScenario} href={hasRun(id) ? `?run=${encodeURIComponent(id)}` : null} />;
            })}
          </div>
          {targets && (
            <div className="-mx-4 overflow-x-auto px-4 md:mx-0 md:px-0">
              <div className="min-w-[700px]">
                <Targets summary={summary} />
              </div>
            </div>
          )}

          <div className="mt-6 flex flex-wrap items-center gap-3">
            <h3 className="w-full type-heading-16 text-fg sm:mr-auto sm:w-auto">All figures</h3>
            <Segmented
              label="Suite"
              value={suite}
              segments={SUITES.filter((s) => summaries[s.id]).map((s) => ({ value: s.id, label: s.name }))}
              onChange={setSuite}
            />
            <Segmented label="View" className="max-w-full overflow-x-auto" value={key(current)} segments={views.map((v) => ({ value: key(v), label: viewName(v) }))} onChange={setView} />
          </div>
          <p className="type-body-13 text-fg-tertiary">
            {viewName(current)}: the mean over seeds, and its change against FIFO. Pick a column to plot its seeds.
          </p>
          <div className="-mx-4 overflow-x-auto px-4 md:mx-0 md:px-0">
          <Table data-testid="board-table">
            <TableHeader>
              <TableRow>
                <TableHead>Policy</TableHead>
                {metrics.map((m) => (
                  <TableHead key={m} className="text-right">
                    <button
                      type="button"
                      aria-pressed={m === chosen}
                      className={cn(
                        "max-w-40 min-w-24 cursor-pointer text-right hover:text-fg",
                        m === chosen && "text-fg underline underline-offset-4",
                      )}
                      onClick={() => setMetric(m)}
                    >
                      {summary.metrics[m]?.label ?? m}
                    </button>
                  </TableHead>
                ))}
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((row) => (
                <TableRow key={row.label} data-testid={`board-row-${row.policy}`}>
                  <TableCell className="whitespace-nowrap">
                    <div className="type-label-13 text-fg">{POLICY_NAME[row.label] ?? row.label}</div>
                  </TableCell>
                  {metrics.map((m) => {
                    const cell = row.cells[m]!;
                    const better = cell.comparison ? isBetter(cell.comparison, summary.metrics[m]!) : null;
                    return (
                      <TableCell key={m} className="text-right">
                        <div className="type-mono-13 text-fg">{formatStat(cell.stats, summary.metrics[m]!)}</div>
                        {cell.comparison && (
                          <div
                            className={cn(
                              "type-mono-12",
                              better === true && "text-fg-success",
                              better === false && "text-fg-danger",
                              better === null && "text-fg-tertiary",
                            )}
                            title={`better than FIFO on ${cell.comparison.better_seeds} of ${cell.comparison.seeds} seeds`}
                          >
                            {formatChange(cell.comparison)} · {cell.comparison.better_seeds}/{cell.comparison.seeds}
                          </div>
                        )}
                      </TableCell>
                    );
                  })}
                </TableRow>
              ))}
            </TableBody>
          </Table>
          </div>
          <p className="type-body-13 text-fg-tertiary">
            Green is better than FIFO, red worse; n/n counts the seeds where the policy beat FIFO on the same seed.
          </p>
          {info && (
            <div className="flex flex-col gap-2">
              <h3 className="type-heading-16 text-fg">{info.label}, every seed</h3>
              <p className="type-body-13 text-fg-tertiary">One dot per seed; the bar is the mean.</p>
              <DotPlot
                points={seedPoints(summary, current.scenario, current.variant, chosen)}
                policies={policies}
                info={info}
                focus={focusRow}
                tickLabel={(label) => ticks[label] ?? label}
              />
            </div>
          )}
          <p className="type-body-13 text-fg-tertiary">
            Reproduce: <code className="type-mono-12 text-fg-secondary">{summary.command}</code>
          </p>
        </div>
      </div>
      {loadModels && (
        <aside aria-label="Models" className="flex w-full shrink-0 flex-col border-t border-line bg-page lg:w-80 lg:overflow-y-auto lg:border-t-0 lg:border-l">
          <PanelHeader title="Models" meta="kept by the ablation" />
          {models ? (
            <>
              <ModelsCard models={models} />
              {models.flow_density && (
                <>
                  <PanelHeader title="Flow against density" meta={`${models.flow_density.scenario}, FIFO`} />
                  <FlowCard models={models} />
                </>
              )}
            </>
          ) : (
            <p className="p-4 type-body-13 text-fg-tertiary">No models trained here yet: run swarmshift train, then keep.</p>
          )}
        </aside>
      )}
    </div>
  );
}
