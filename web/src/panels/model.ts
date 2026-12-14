// What the replay's panels say, from the log alone: why a worker got their task (the
// policy's logged scores, never recomputed), the KPIs so far, and the supervisor's overrides.
import type { AssignEvent, FlagEvent, ForecastEvent, KpiEvent } from "../log/types";
import { formatClock } from "../replay/clock";

export interface ThresholdClass {
  cls: string;
  p: number; // probability of taking up the class: s² / (s² + θ²)
  s: number; // the class's stimulus
  theta: number; // the worker's threshold for it
  chosen: boolean; // the class of the task they were given
}

export type Reason =
  | { kind: "threshold"; text: string; classes: ThresholdClass[] }
  | { kind: "scores"; text: string; rows: { name: string; value: number }[] };

// Swarmshift logs P.<class>, s.<class> and theta.<class> for each class it weighed; other
// policies log their own scores, and FIFO none.
export function reasonFor(assign: AssignEvent, chosenClass: string | null): Reason {
  const scores = assign.scores;
  const classes = Object.keys(scores)
    .filter((k) => k.startsWith("P."))
    .map((k) => k.slice(2))
    .filter((cls) => scores[`s.${cls}`] !== undefined && scores[`theta.${cls}`] !== undefined);
  if (classes.length) {
    return {
      kind: "threshold",
      text: assign.reason,
      classes: classes
        .map((cls) => ({
          cls,
          p: scores[`P.${cls}`]!,
          s: scores[`s.${cls}`]!,
          theta: scores[`theta.${cls}`]!,
          chosen: cls === chosenClass,
        }))
        .sort((a, b) => b.p - a.p),
    };
  }
  return {
    kind: "scores",
    text: assign.reason,
    rows: Object.entries(scores).map(([name, value]) => ({ name, value })),
  };
}

// The response threshold curve P(s) = s² / (s² + θ²) from s = 0 to sMax in equal steps.
export function thresholdCurve(theta: number, sMax: number, steps: number): { s: number; p: number }[] {
  return Array.from({ length: steps + 1 }, (_, i) => {
    const s = (sMax * i) / steps;
    const p = s === 0 && theta === 0 ? 1 : (s * s) / (s * s + theta * theta);
    return { s, p };
  });
}

// The four Round 2 targets' goals against FIFO on the same seed: a relative change, or
// percentage points for orders on time (TARGETS in grid/summary.py; tests/
// test_viewer_constants.py keeps the two in step).
export const KPI_GOALS = { idle_min: -0.2, blocked_min: -0.3, on_time_share: 5, wrong_location_picks: -0.5 };

export type KpiKey = "idle" | "blocked" | "on_time" | "wrong";

const minus = (text: string) => text.replace("-", "\u2212");
const signed = (x: number, digits: number) => minus(`${x > 0 ? "+" : ""}${x.toFixed(digits)}`);

// A KPI's value at a KPI event: minutes, a share in percent, or a count. null when the log
// doesn't track it, or (on time) before any truck has left.
export function kpiValue(key: KpiKey, e: KpiEvent): number | null {
  if (key === "idle") return e.idle_while_queued_ms / 60_000;
  if (key === "blocked") return e.blocked_ms / 60_000;
  if (key === "wrong") return e.wrong_location_picks ?? null;
  const { orders_on_time: on, orders_late: late } = e;
  return on == null || late == null || on + late === 0 ? null : (100 * on) / (on + late);
}

export interface KpiTile {
  key: KpiKey;
  label: string;
  info: string;
  value: string;
  unit: string;
  delta: string | null; // against FIFO at the same moment
  better: boolean | null; // whether that is better than FIFO
  goal: string;
  note: string | null; // why there is no value yet
}

const TILES: { key: KpiKey; label: string; info: string; unit: string; goal: number; points: boolean }[] = [
  { key: "idle", label: "Idle while work waits", info: "Minutes people and vehicles stood idle with tasks waiting", unit: "min", goal: KPI_GOALS.idle_min, points: false },
  { key: "blocked", label: "Blocked in aisles", info: "Minutes people were held at a full aisle or a truck", unit: "min", goal: KPI_GOALS.blocked_min, points: false },
  { key: "on_time", label: "Orders on their truck", info: "Share of orders loaded before their truck left", unit: "%", goal: KPI_GOALS.on_time_share, points: true },
  { key: "wrong", label: "Wrong-location picks", info: "Picks sent to a location the SKU wasn't at", unit: "", goal: KPI_GOALS.wrong_location_picks, points: false },
];

// The FIFO run to set a run's KPIs against: FIFO on the same scenario and seed, for a run of
// another policy whose id names no change but the models it used (`-k0`, `-kaf`), which FIFO
// doesn't use. null for FIFO itself or a changed workload (orders, absence, overrides).
export function fifoBaseline(
  runId: string | undefined,
  run: { scenario: string; policy: string; seed: number },
): string | null {
  if (!runId || run.policy === "fifo") return null;
  const base = `${run.scenario}-${run.policy}-${run.seed}`;
  return runId === base || (runId.startsWith(`${base}-k`) && /^[a-z0]+$/.test(runId.slice(base.length + 2)))
    ? `${run.scenario}-fifo-${run.seed}`
    : null;
}

// The run's KPIs so far, each against FIFO on the same seed at the same moment.
export function kpiTiles(kpi: KpiEvent | null, fifo: KpiEvent | null): KpiTile[] {
  return TILES.map((t) => {
    const v = kpi ? kpiValue(t.key, kpi) : null;
    const f = fifo ? kpiValue(t.key, fifo) : null;
    const goal = `goal ${t.points ? `${signed(t.goal, 0)} pts` : `${signed(t.goal * 100, 0)}%`}`;
    let delta: string | null = null;
    let better: boolean | null = null;
    if (v !== null && f !== null && (t.points || f > 0)) {
      const change = t.points ? v - f : (v - f) / f;
      delta = t.points ? `${signed(change, 1)} pts` : `${signed(change * 100, 0)}%`;
      better = change === 0 ? null : t.key === "on_time" ? change > 0 : change < 0;
    }
    const value = v === null ? (kpi && t.key === "on_time" ? "\u2013" : "n/a") : t.key === "on_time" ? v.toFixed(1) : Math.round(v).toLocaleString("en-US");
    return {
      key: t.key,
      label: t.label,
      info: t.info,
      value,
      unit: v === null ? "" : t.unit,
      delta,
      better,
      goal,
      note: kpi && v === null && t.key === "on_time" ? "No truck has left yet" : null,
    };
  });
}

// A KPI's values over the shift up to now, for a sparkline; moments without a value are skipped.
export function sparkPoints(series: KpiEvent[], key: KpiKey, tMs: number): { t: number; v: number }[] {
  return series.flatMap((e) => {
    const v = e.t <= tMs ? kpiValue(key, e) : null;
    return v === null ? [] : [{ t: e.t, v }];
  });
}

// An override as the supervisor would say it.
export function describeOverride(spec: Record<string, string>): string {
  if (spec.type === "reassign") return `${spec.t} give ${spec.task} to ${spec.worker}`;
  if (spec.type === "send_vehicle") return `${spec.t} send ${spec.vehicle} to ${spec.to}`;
  return `${spec.t} ${spec.type}`;
}

// models.json as `swarmshift train`, `tune` and `keep` write it (spec §5.7). Every section
// is optional: a folder may hold some models and not others.
interface Rates {
  flagged: number;
  found: number;
  precision: number | null;
  recall: number | null;
}
export interface Verdict {
  kept: boolean;
  offline: boolean;
  wins: Record<string, number>;
  losses: Record<string, number>;
  seeds: number;
  reason: string;
}
export interface ModelsManifest {
  kept?: string[];
  verdicts?: Record<string, Verdict>;
  forecaster?: { mae: number; baseline_mae: number; passes: boolean };
  task_times?: { mae_s: number; standard_mae_s: number; passes: boolean };
  anomaly?: {
    passes: boolean;
    test: { scans: number; anomalies: number; rule: Rates; model: Rates; both: Rates };
  };
  tuned?: {
    params: Record<string, number>;
    defaults: Record<string, number>;
    trials: number;
    passes: boolean;
    check: { seeds: string; best: number; defaults: number };
  };
  flow_density?: {
    scenario: string;
    levels: number[];
    aisle_hours: number[];
    picks_per_hour: number[];
    k_measured: number | null;
  };
}

export interface ForecastPoint {
  t: number;
  predicted: number;
  baseline: number;
  actual: number | null; // what arrived, once the horizon has passed
}

// The classes the forecaster predicts, in the log's order.
export function forecastClasses(forecasts: ForecastEvent[]): string[] {
  return forecasts.length ? Object.keys(forecasts[0]!.predicted) : [];
}

// One class's forecasts over the shift. A tick's actual arrivals are shown only once its
// horizon has passed: before then the replay doesn't know them yet.
export function forecastSeries(forecasts: ForecastEvent[], cls: string, tMs: number): ForecastPoint[] {
  return forecasts.map((e) => ({
    t: e.t,
    predicted: e.predicted[cls] ?? 0,
    baseline: e.baseline[cls] ?? 0,
    actual: e.t + e.horizon_ms <= tMs ? (e.actual[cls] ?? 0) : null,
  }));
}

export interface FlagRow {
  time: string;
  sku: string;
  location: string;
  by: string; // what fired: the rule, the model with its score, or both
  hint: string | null; // the face its next picks go to, if any
  count: string | null; // the count it queued, if any
}

export function flagRows(flags: FlagEvent[], shiftStart: string): FlagRow[] {
  return flags.map((f) => {
    const score = f.score === null ? "" : ` (${f.score.toFixed(2)})`;
    const by = f.rule && f.model ? `rule and model${score}` : f.model ? `model${score}` : "rule";
    return {
      time: formatClock(shiftStart, f.t),
      sku: f.sku,
      location: f.location,
      by,
      hint: f.hint ?? null,
      count: f.count ?? null,
    };
  });
}

export function flagDetail(r: FlagRow): string {
  const hint = r.hint ? `picks go to ${r.hint}` : "no other face known";
  const count = r.count ? `count ${r.count}` : "no count queued";
  return `${r.by} · ${hint} · ${count}`;
}

export interface ModelRow {
  name: string;
  kept: boolean;
  offline: string; // the offline test's figures, or why there are none
  passes: boolean | null;
  verdict: string;
}

const MODEL_ORDER = ["forecaster", "task_times", "anomaly", "tuned"] as const;

function offlineText(m: ModelsManifest, name: (typeof MODEL_ORDER)[number]): [string, boolean | null] {
  if (name === "forecaster" && m.forecaster)
    return [
      `MAE ${m.forecaster.mae.toFixed(1)} against ${m.forecaster.baseline_mae.toFixed(1)} for the last hour's average`,
      m.forecaster.passes,
    ];
  if (name === "task_times" && m.task_times)
    return [
      `MAE ${m.task_times.mae_s.toFixed(1)} s against ${m.task_times.standard_mae_s.toFixed(1)} s for standard times`,
      m.task_times.passes,
    ];
  if (name === "anomaly" && m.anomaly) {
    const t = m.anomaly.test;
    return [`finds ${t.both.found} of ${t.anomalies} with the rule, the rule alone ${t.rule.found}`, m.anomaly.passes];
  }
  if (name === "tuned" && m.tuned) {
    const c = m.tuned.check;
    return [
      `${c.best.toFixed(3)} against ${c.defaults.toFixed(3)} for the defaults on seeds ${c.seeds}`,
      m.tuned.passes,
    ];
  }
  return ["not trained", null];
}

// Each model's offline test and keep-or-drop verdict, for the models card.
export function modelRows(m: ModelsManifest): ModelRow[] {
  const kept = new Set(m.kept ?? []);
  return MODEL_ORDER.map((name) => {
    const [offline, passes] = offlineText(m, name);
    return {
      name,
      kept: kept.has(name),
      offline,
      passes,
      verdict: m.verdicts?.[name]?.reason ?? "not judged yet: run swarmshift keep",
    };
  });
}

// Tuned parameters beside their defaults, where the search moved them. A pair of whole
// numbers is a count (k*, R); anything else shows two decimals.
export function tunedRows(m: ModelsManifest): { name: string; tuned: string; default: string }[] {
  const t = m.tuned;
  if (!t) return [];
  return Object.entries(t.params).flatMap(([name, value]) => {
    const was = t.defaults[name];
    if (was === undefined || was === value) return [];
    const text = (x: number) => (Number.isInteger(value) && Number.isInteger(was) ? String(x) : x.toFixed(2));
    return [{ name, tuned: text(value), default: text(was) }];
  });
}

// Which of the two columns runs use: the tuned values only when keep kept the tuning.
export function tunedCaption(m: ModelsManifest): string {
  return (m.kept ?? []).includes("tuned")
    ? "Runs use the tuned values."
    : "Runs use the defaults, as swarmshift keep dropped the tuning.";
}

export interface FlowCurve {
  scenario: string;
  points: { people: number; picksPerHour: number }[];
  kMeasured: number | null;
  kCap: number | null; // the cap runs use: tuned if the tuning was kept, else the default
  capTuned: boolean;
}

// The measured flow-density curve (picks an hour per aisle against people in it), with the
// cap where it peaks and the cap the tuning picked.
export function flowCurve(m: ModelsManifest): FlowCurve | null {
  const f = m.flow_density;
  if (!f) return null;
  return {
    scenario: f.scenario,
    points: f.levels.map((people, i) => ({ people, picksPerHour: f.picks_per_hour[i]! })),
    kMeasured: f.k_measured,
    ...runCap(m),
  };
}

function runCap(m: ModelsManifest): { kCap: number | null; capTuned: boolean } {
  const tuned = m.kept?.includes("tuned") ?? false;
  const k = tuned ? m.tuned?.params.k_star : m.tuned?.defaults.k_star;
  return { kCap: k ?? null, capTuned: tuned && k != null };
}

export function flowCaption(c: FlowCurve): string {
  const peak = `Flow peaks at ${c.kMeasured ?? "n/a"} people`;
  const cap =
    c.kCap === null
      ? ""
      : c.capTuned
        ? `; runs cap an aisle at k* = ${c.kCap}, as tuned`
        : `; runs cap an aisle at k* = ${c.kCap}, the default, as the tuning was dropped`;
  return `${peak}${cap}. In simulation, synthetic data.`;
}
