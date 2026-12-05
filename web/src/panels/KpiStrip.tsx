import type { KpiEvent } from "../log/types";
import { Card } from "@/components/ui/card";
import { kpiCells, sparkPoints } from "./model";

interface Props {
  series: KpiEvent[];
  durationMs: number;
  tMs: number;
}

const W = 120;
const H = 22;

// A KPI's value so far, drawn over the whole shift's scale so the line doesn't rescale as
// the replay plays; the dot is now.
function Sparkline({ series, field, durationMs, tMs }: Props & { field: keyof KpiEvent }) {
  const all = sparkPoints(series, field, Infinity);
  const points = sparkPoints(series, field, tMs);
  if (points.length < 2) return <svg width={W} height={H} aria-hidden />;
  const max = Math.max(1, ...all.map((p) => p.v));
  const x = (t: number) => (t / Math.max(1, durationMs)) * (W - 4) + 2;
  const y = (v: number) => H - 3 - (v / max) * (H - 6);
  const last = points[points.length - 1]!;
  return (
    <svg width={W} height={H} aria-hidden>
      <polyline
        points={points.map((p) => `${x(p.t)},${y(p.v)}`).join(" ")}
        fill="none"
        stroke="#6e6e6e"
        strokeWidth={1.5}
        strokeLinejoin="round"
        strokeLinecap="round"
      />
      <circle cx={x(last.t)} cy={y(last.v)} r={2.5} fill="#e6e6e6" />
    </svg>
  );
}

// The run's KPIs so far, one tile each, from the log's KPI events.
export function KpiStrip({ series, durationMs, tMs }: Props) {
  const latest = [...series].reverse().find((e) => e.t <= tMs) ?? null;
  return (
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-5" data-testid="kpi-strip">
      {kpiCells(latest).map((cell) => (
        <Card key={cell.key} className="px-3 py-2" data-testid={`kpi-${cell.key}`}>
          <div className="text-[11px]">{cell.label}</div>
          <div className="text-sm font-semibold text-foreground tabular-nums">{cell.value}</div>
          {cell.field && <Sparkline series={series} field={cell.field} durationMs={durationMs} tMs={tMs} />}
        </Card>
      ))}
    </div>
  );
}
