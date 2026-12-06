import { useEffect, useMemo, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { cn } from "@/lib/utils";
import type { GridSummary, Target } from "../grid/types";
import { DotPlot } from "./DotPlot";
import {
  ALL_VARIANTS,
  boardRows,
  boardViews,
  comparedMetrics,
  formatChange,
  formatStat,
  isBetter,
  seedPoints,
  shortLabel,
  variantLabel,
} from "./model";

interface Props {
  // Loads a suite's summary; null when the suite has none.
  load(suite: string): Promise<GridSummary | null>;
  scenario?: string; // the scenario shown first (peak if there is one)
  metric?: string; // the KPI plotted first
  hasRun?(id: string): boolean; // whether a run's log is here to replay; all, if not given
}

const SUITES = [
  { id: "main", name: "Main grid" },
  { id: "sensitivity", name: "Sensitivity" },
  { id: "ablation", name: "Ablation" },
];

function TargetsCard({ targets }: { targets: Target[] }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Swarmshift against FIFO on peak: the targets</CardTitle>
      </CardHeader>
      <CardContent>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>KPI</TableHead>
              <TableHead className="text-right">Goal</TableHead>
              <TableHead className="text-right">Measured</TableHead>
              <TableHead className="text-right">Seeds better</TableHead>
              <TableHead className="text-right">Met</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {targets.map((t) => (
              <TableRow key={t.metric} data-testid={`target-${t.metric}`}>
                <TableCell className="text-foreground">{t.label}</TableCell>
                <TableCell className="text-right">{formatChange({ change: t.goal, unit: t.unit })}</TableCell>
                <TableCell className="text-right text-foreground">{formatChange(t)}</TableCell>
                <TableCell className="text-right">
                  {t.better_seeds} of {t.seeds}
                </TableCell>
                <TableCell className="text-right">
                  {t.met === null ? (
                    <Badge>n/a</Badge>
                  ) : (
                    <Badge variant={t.met ? "ok" : "bad"}>{t.met ? "✓ met" : "✗ not met"}</Badge>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}

// The KPI board: the grid's figures per scenario and policy, each against FIFO, from
// summary.json. Every figure is from the simulation, and the board says so first.
export function BoardView({ load, scenario = "peak", metric: firstMetric, hasRun = () => true }: Props) {
  const [suite, setSuite] = useState("main");
  const [summaries, setSummaries] = useState<Record<string, GridSummary | null | undefined>>({});
  const [view, setView] = useState<string | null>(null);
  const [metric, setMetric] = useState<string | null>(firstMetric ?? null);

  useEffect(() => {
    for (const s of SUITES) void load(s.id).then((found) => setSummaries((had) => ({ ...had, [s.id]: found })));
  }, [load]);

  const summary = summaries[suite];
  const views = useMemo(() => (summary ? boardViews(summary) : []), [summary]);
  const key = (v: { scenario: string; variant: string }) => `${v.scenario}/${v.variant}`;
  const current = views.find((v) => key(v) === view) ?? views.find((v) => v.scenario === scenario) ?? views[0];

  if (summary === undefined) return <p data-testid="board-loading">Loading the grid summary…</p>;
  if (summary === null || !current) {
    return (
      <Card data-testid="board-empty" className="p-6">
        <p className="text-foreground">There is no grid summary here yet.</p>
        <p className="mt-2 text-xs">
          Run <code className="text-foreground">swarmshift grid --runs &lt;folder&gt;</code> to make one: it writes{" "}
          <code>summary.json</code> next to the runs the viewer plays.
        </p>
      </Card>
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
  const canReplay = suite === "main";
  // The view's name: the scenario, and the variant unless the view shows every one.
  const viewName = (v: { scenario: string; variant: string }) =>
    [v.scenario, v.variant === ALL_VARIANTS ? "" : variantLabel(v.variant, suite)].filter(Boolean).join(" · ");

  return (
    <section className="flex flex-col gap-4" data-testid="board">
      <p className="rounded-lg border border-warn/40 px-3 py-2 text-xs text-foreground" data-testid="board-label">
        {summary.label}
      </p>
      <div className="flex flex-wrap items-center gap-2">
        {SUITES.filter((s) => summaries[s.id]).map((s) => (
          <Button key={s.id} size="sm" variant={s.id === suite ? "default" : "outline"} onClick={() => setSuite(s.id)}>
            {s.name}
          </Button>
        ))}
        <span className="mx-2 h-4 w-px bg-border" />
        {views.map((v) => (
          <Button
            key={key(v)}
            size="sm"
            variant={key(v) === key(current) ? "default" : "ghost"}
            onClick={() => setView(key(v))}
          >
            {viewName(v)}
          </Button>
        ))}
      </div>
      {suite === "main" && summary.targets.length > 0 && <TargetsCard targets={summary.targets} />}
      <Card>
        <CardHeader>
          <CardTitle>{viewName(current)}: mean over seeds, change against FIFO</CardTitle>
          <span className="text-[11px]">Pick a column to plot its seeds</span>
        </CardHeader>
        <CardContent>
          <Table data-testid="board-table">
            <TableHeader>
              <TableRow>
                <TableHead>Policy</TableHead>
                {metrics.map((m) => (
                  <TableHead key={m} className="text-right">
                    <button
                      type="button"
                      className={cn(
                        "text-right hover:text-foreground",
                        m === chosen && "text-foreground underline underline-offset-4",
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
                  <TableCell className="whitespace-nowrap text-foreground">
                    <div>{row.label}</div>
                    {canReplay && hasRun(`${current.scenario}-${row.policy}-0`) && (
                      <a
                        className="text-[11px] text-muted-foreground hover:text-foreground"
                        href={`?run=${encodeURIComponent(`${current.scenario}-${row.policy}-0`)}`}
                      >
                        ▶ replay seed 0
                      </a>
                    )}
                  </TableCell>
                  {metrics.map((m) => {
                    const cell = row.cells[m]!;
                    const better = cell.comparison ? isBetter(cell.comparison, summary.metrics[m]!) : null;
                    return (
                      <TableCell key={m} className="text-right">
                        <div className="text-foreground">{formatStat(cell.stats, summary.metrics[m]!)}</div>
                        {cell.comparison && (
                          <div
                            className={cn("text-[11px]", better === true && "text-ok", better === false && "text-bad")}
                            title={`better than FIFO on ${cell.comparison.better_seeds} of ${cell.comparison.seeds} seeds`}
                          >
                            {better === true ? "▲ " : better === false ? "▼ " : ""}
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
          <p className="mt-2 text-[11px]">
            ▲ better than FIFO, ▼ worse; n/n counts the seeds where the policy beat FIFO on the same seed.
          </p>
        </CardContent>
      </Card>
      {info && (
        <Card>
          <CardHeader>
            <CardTitle>{info.label}, every seed</CardTitle>
            <span className="text-[11px]">bar: the mean</span>
          </CardHeader>
          <CardContent>
            <DotPlot
              points={seedPoints(summary, current.scenario, current.variant, chosen)}
              policies={policies}
              info={info}
              focus={focusRow}
              tickLabel={(label) => ticks[label] ?? label}
            />
          </CardContent>
        </Card>
      )}
      <p className="text-[11px]">
        Reproduce: <code className="text-foreground">{summary.command}</code>
      </p>
    </section>
  );
}
