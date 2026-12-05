// What the replay's panels say, from the log alone: why a worker got their task (the
// policy's logged scores, never recomputed), the KPIs so far, and the supervisor's overrides.
import type { AssignEvent, KpiEvent } from "../log/types";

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

export interface KpiCell {
  key: string;
  label: string;
  value: string;
  field: keyof KpiEvent | null; // the field its sparkline follows
}

const minutes = (ms: number | null | undefined) =>
  ms == null ? "n/a" : `${Math.round(ms / 60_000).toLocaleString("en-US")} min`;

// The KPIs so far in the shift, from the last KPI event.
export function kpiCells(kpi: KpiEvent | null): KpiCell[] {
  const onTime = kpi?.orders_on_time;
  const late = kpi?.orders_late;
  let share = "n/a";
  if (onTime != null && late != null)
    share = onTime + late ? `${((100 * onTime) / (onTime + late)).toFixed(1)}%` : "no truck yet";
  const wrong = kpi?.wrong_location_picks;
  return [
    {
      key: "idle_while_queued_ms",
      label: "Idle while work waits",
      value: minutes(kpi?.idle_while_queued_ms),
      field: "idle_while_queued_ms",
    },
    { key: "blocked_ms", label: "Blocked in aisles", value: minutes(kpi?.blocked_ms), field: "blocked_ms" },
    { key: "on_time", label: "Orders on their truck", value: share, field: "orders_on_time" },
    {
      key: "wrong_location_picks",
      label: "Wrong-location picks",
      value: wrong == null ? "n/a" : String(wrong),
      field: "wrong_location_picks",
    },
    {
      key: "tasks",
      label: "Tasks",
      value: kpi ? `${kpi.tasks_done} done · ${kpi.tasks_waiting} waiting` : "n/a",
      field: "tasks_waiting",
    },
  ];
}

// A KPI's values over the shift up to now, for a sparkline; events without the field are skipped.
export function sparkPoints(series: KpiEvent[], field: keyof KpiEvent, tMs: number): { t: number; v: number }[] {
  return series.flatMap((e) => {
    const v = e[field];
    return e.t <= tMs && typeof v === "number" ? [{ t: e.t, v }] : [];
  });
}

// An override as the supervisor would say it.
export function describeOverride(spec: Record<string, string>): string {
  if (spec.type === "reassign") return `${spec.t} give ${spec.task} to ${spec.worker}`;
  if (spec.type === "send_vehicle") return `${spec.t} send ${spec.vehicle} to ${spec.to}`;
  return `${spec.t} ${spec.type}`;
}
