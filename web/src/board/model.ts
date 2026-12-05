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

// "task_times_80" -> "task times 80%"; the main suite's "base" has no name.
export function variantLabel(variant: string): string {
  if (variant === "base") return "";
  const match = /^(.+)_(\d+)$/.exec(variant);
  const name = match ? VARIANTS[match[1]!] : undefined;
  return name ? name(match![2]!) : variant;
}

const unique = <T>(items: T[], key: (item: T) => string): T[] => {
  const seen = new Set<string>();
  return items.filter((item) => !seen.has(key(item)) && seen.add(key(item)));
};

// Scenario and variant pairs, in the order the suite ran them.
export function boardViews(summary: GridSummary): BoardView[] {
  return unique(summary.cells, (c) => `${c.scenario}/${c.variant}`).map((c) => ({
    scenario: c.scenario,
    variant: c.variant,
  }));
}

// The metrics compared with FIFO, in the summary's metric order.
export function comparedMetrics(summary: GridSummary): string[] {
  const compared = new Set(summary.comparisons.map((c) => c.metric));
  return Object.keys(summary.metrics).filter((m) => compared.has(m));
}

export function boardRows(summary: GridSummary, scenario: string, variant: string): BoardRow[] {
  const cells = summary.cells.filter((c: Cell) => c.scenario === scenario && c.variant === variant);
  const metrics = comparedMetrics(summary);
  return cells.map((cell) => ({
    policy: cell.policy,
    seeds: cell.seeds,
    cells: Object.fromEntries(
      metrics.map((metric) => [
        metric,
        {
          stats: cell.stats[metric] ?? null,
          comparison:
            summary.comparisons.find(
              (c) =>
                c.scenario === scenario && c.variant === variant && c.policy === cell.policy && c.metric === metric,
            ) ?? null,
        },
      ]),
    ),
  }));
}

export function seedPoints(summary: GridSummary, scenario: string, variant: string, metric: string): SeedPoint[] {
  return summary.runs.flatMap((run) => {
    const value = run.metrics[metric];
    if (run.scenario !== scenario || run.variant !== variant || value == null) return [];
    return [{ policy: run.policy, seed: run.seed, value }];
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
