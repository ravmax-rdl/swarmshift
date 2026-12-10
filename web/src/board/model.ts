// The KPI board's view of summary.json: which scenarios it shows, each policy's figures
// against FIFO, and the per-seed values behind them. Formatting lives here so the board
// and its tests agree on every number's text.
import type { Cell, Comparison, GridSummary, MetricInfo, Stats } from "../grid/types";

export interface BoardView {
  scenario: string;
  variant: string;
}

export interface BoardCell {
  stats: Stats | null;
  comparison: Comparison | null; // null for FIFO itself, or a metric it isn't compared on
}

export interface BoardRow {
  policy: string;
  variant: string;
  label: string; // the policy, or in the ablation the policy and its variant
  seeds: number[];
  cells: Record<string, BoardCell>;
}

export interface SeedPoint {
  policy: string;
  seed: number;
  value: number;
}

const VARIANTS: Record<string, (pct: string) => string> = {
  task_times: (pct) => `task times ${pct}%`,
  staff: (pct) => `staffing ${pct}%`,
};

// The ablation's variants, named for the model each switches off (spec §5.7).
const ABLATION: Record<string, string> = {
  base: "all four models",
  no_anomaly: "without the anomaly detector",
  no_forecaster: "without the forecaster",
  no_task_times: "without the task-time model",
  untuned: "untuned",
  rules_only: "rules only",
};

// Short names for the dot plot's axis, where the full ones don't fit.
const ABLATION_SHORT: Record<string, string> = {
  base: "all models",
  no_anomaly: "no anomaly",
  no_forecaster: "no forecaster",
  no_task_times: "no task times",
  untuned: "untuned",
  rules_only: "rules only",
};

// A row's name on the dot plot's axis.
export function shortLabel(row: Pick<BoardRow, "policy" | "variant" | "label">, suite: string): string {
  return suite === "ablation" && row.policy !== "fifo" ? (ABLATION_SHORT[row.variant] ?? row.variant) : row.label;
}

// The ablation's board shows a scenario's variants side by side, as rows: its views name
// this in place of one variant.
export const ALL_VARIANTS = "*";

// "task_times_80" -> "task times 80%"; the main suite's "base" has no name.
export function variantLabel(variant: string, suite = "main"): string {
  if (suite === "ablation") return ABLATION[variant] ?? variant.replaceAll("_", " ");
  if (variant === "base") return "";
  const match = /^(.+)_(\d+)$/.exec(variant);
  const name = match ? VARIANTS[match[1]!] : undefined;
  return name ? name(match![2]!) : variant;
}

const unique = <T>(items: T[], key: (item: T) => string): T[] => {
  const seen = new Set<string>();
  return items.filter((item) => !seen.has(key(item)) && seen.add(key(item)));
};

const ablation = (summary: GridSummary) => summary.suite === "ablation";

// Scenario and variant pairs, in the order the suite ran them; the ablation's scenarios once
// each, with every variant.
export function boardViews(summary: GridSummary): BoardView[] {
  if (ablation(summary))
    return unique(summary.cells, (c) => c.scenario).map((c) => ({ scenario: c.scenario, variant: ALL_VARIANTS }));
  return unique(summary.cells, (c) => `${c.scenario}/${c.variant}`).map((c) => ({
    scenario: c.scenario,
    variant: c.variant,
  }));
}

const inView = (variant: string, wanted: string) => wanted === ALL_VARIANTS || variant === wanted;

// A row's name: the policy, and in the ablation the variant of Swarmshift it ran.
function rowLabel(summary: GridSummary, policy: string, variant: string): string {
  if (!ablation(summary) || policy === "fifo") return policy;
  return `${policy}, ${variantLabel(variant, "ablation")}`;
}

// The metrics compared with FIFO, in the summary's metric order.
export function comparedMetrics(summary: GridSummary): string[] {
  const compared = new Set(summary.comparisons.map((c) => c.metric));
  return Object.keys(summary.metrics).filter((m) => compared.has(m));
}

export function boardRows(summary: GridSummary, scenario: string, variant: string): BoardRow[] {
  const cells = summary.cells.filter((c: Cell) => c.scenario === scenario && inView(c.variant, variant));
  const metrics = comparedMetrics(summary);
  return cells.map((cell) => ({
    policy: cell.policy,
    variant: cell.variant,
    label: rowLabel(summary, cell.policy, cell.variant),
    seeds: cell.seeds,
    cells: Object.fromEntries(
      metrics.map((metric) => [
        metric,
        {
          stats: cell.stats[metric] ?? null,
          comparison:
            summary.comparisons.find(
              (c) =>
                c.scenario === scenario &&
                c.variant === cell.variant &&
                c.policy === cell.policy &&
                c.metric === metric,
            ) ?? null,
        },
      ]),
    ),
  }));
}

export function seedPoints(summary: GridSummary, scenario: string, variant: string, metric: string): SeedPoint[] {
  return summary.runs.flatMap((run) => {
    const value = run.metrics[metric];
    if (run.scenario !== scenario || !inView(run.variant, variant) || value == null) return [];
    return [{ policy: rowLabel(summary, run.policy, run.variant), seed: run.seed, value }];
  });
}

// A number in a metric's unit: shares as percentages, large values whole with separators.
export function formatValue(value: number, info: MetricInfo): string {
  if (info.unit === "share") return `${(value * 100).toFixed(1)}%`;
  const digits = Math.abs(value) >= 100 ? 0 : 1;
  return `${value.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits })} ${info.unit}`;
}

export function formatStat(stats: Stats | null, info: MetricInfo): string {
  return stats ? formatValue(stats.mean, info) : "n/a";
}

const signed = (x: number, digits: number) => `${x > 0 ? "+" : ""}${x.toFixed(digits)}`;

// The change in the mean against FIFO: relative as a percentage, shares in points.
export function formatChange(c: Pick<Comparison, "change" | "unit">): string {
  if (c.change === null) return "n/a";
  return c.unit === "points" ? `${signed(c.change, 1)} pts` : `${signed(c.change * 100, 1)}%`;
}

// Whether a change is in the metric's better direction (null when it has none).
export function isBetter(c: Pick<Comparison, "change">, info: MetricInfo): boolean | null {
  if (c.change === null || info.better === null || c.change === 0) return null;
  return info.better === "lower" ? c.change < 0 : c.change > 0;
}

// The Round 2 targets are measured on one cell: the main grid's peak, base settings.
export const TARGET_SCENARIO = "peak";

// A target's seeds (the board's seed plot): Swarmshift's change against FIFO's run with the
// same seed, relative or (for shares) in points, and whether it is in the better direction.
// Seeds without both values are left out, as the summary's own count leaves them out.
export function seedChanges(
  summary: GridSummary,
  metric: string,
  scenario = TARGET_SCENARIO,
): { seed: number; change: number; better: boolean }[] {
  const info = summary.metrics[metric];
  const bySeed = (policy: string) =>
    new Map(
      summary.runs
        .filter((r) => r.scenario === scenario && r.variant === "base" && r.policy === policy && r.metrics[metric] != null)
        .map((r) => [r.seed, r.metrics[metric]!]),
    );
  const fifo = bySeed("fifo");
  const mine = bySeed("swarmshift");
  return [...mine.entries()]
    .filter(([seed]) => fifo.has(seed))
    .sort((a, b) => a[0] - b[0])
    .map(([seed, p]) => {
      const f = fifo.get(seed)!;
      const change = info?.points ? (p - f) * 100 : f === 0 ? 0 : (p - f) / f;
      return { seed, change, better: info?.better === "higher" ? p > f : p < f };
    });
}
