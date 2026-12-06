import { useState } from "react";
import { Card } from "@/components/ui/card";
import type { ForecastEvent } from "../log/types";
import { formatClock } from "../replay/clock";
import { forecastClasses, type ForecastPoint, forecastSeries } from "./model";

interface Props {
  forecasts: ForecastEvent[];
  durationMs: number;
  tMs: number;
  shiftStart: string;
}

// The first three slots of the validated dark palette (dataviz skill): every pair separates
// for colour-blind readers, and each series has a second cue (solid, dashed, dots).
const SERIES = {
  predicted: { color: "#338ced", label: "forecast" },
  baseline: { color: "#e76624", label: "last hour's average" },
  actual: { color: "#00a888", label: "arrived" },
} as const;

const W = 180;
const H = 60;
const PAD = 4;

function Swatch({ series }: { series: keyof typeof SERIES }) {
  const { color } = SERIES[series];
  return (
    <svg width={16} height={8} aria-hidden className="inline-block">
      {series === "actual" ? (
        <circle cx={8} cy={4} r={2.5} fill={color} />
      ) : (
        <line
          x1={1}
          x2={15}
          y1={4}
          y2={4}
          stroke={color}
          strokeWidth={2}
          strokeDasharray={series === "baseline" ? "3 2" : undefined}
          strokeLinecap="round"
        />
      )}
    </svg>
  );
}

const fmt = (v: number | null) => (v === null ? "…" : v.toFixed(1));

// One class's forecasts over the whole shift's scale, its own y scale (the classes differ by
// tens), with now as a vertical rule. Hovering a tick reads its values out above.
function Multiple({
  cls,
  points,
  durationMs,
  tMs,
  shiftStart,
}: {
  cls: string;
  points: ForecastPoint[];
  durationMs: number;
  tMs: number;
  shiftStart: string;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const shown = points.filter((p) => p.t <= tMs);
  const max = Math.max(1, ...points.flatMap((p) => [p.predicted, p.baseline, p.actual ?? 0]));
  const x = (t: number) => PAD + (t / Math.max(1, durationMs)) * (W - 2 * PAD);
  const y = (v: number) => H - PAD - (v / max) * (H - 2 * PAD);
  const line = (key: "predicted" | "baseline") => shown.map((p) => `${x(p.t)},${y(p[key])}`).join(" ");
  const read = hover !== null ? points[hover] : shown[shown.length - 1];
  const pick = (e: React.MouseEvent<SVGSVGElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    const t = ((e.clientX - box.left) / box.width) * W;
    let best: number | null = null;
    shown.forEach((p, i) => {
      if (best === null || Math.abs(x(p.t) - t) < Math.abs(x(points[best]!.t) - t)) best = i;
    });
    setHover(best);
  };
  return (
    <Card className="px-3 py-2" data-testid={`forecast-${cls}`}>
      <div className="flex items-baseline justify-between text-[11px]">
        <span className="text-foreground">{cls}</span>
        <span className="tabular-nums">{read ? formatClock(shiftStart, read.t).slice(0, 5) : ""}</span>
      </div>
      <div className="flex gap-2 text-[11px] tabular-nums text-foreground">
        {(["predicted", "baseline", "actual"] as const).map((k) => (
          <span key={k} className="inline-flex items-center gap-0.5">
            <Swatch series={k} />
            {read ? fmt(read[k]) : "…"}
          </span>
        ))}
      </div>
      <svg
        width="100%"
        viewBox={`0 0 ${W} ${H}`}
        className="mt-1 h-[60px] w-full"
        onMouseMove={pick}
        onMouseLeave={() => setHover(null)}
        role="img"
        aria-label={`${cls}: forecast arrivals in the next 30 minutes, the last hour's average, and what arrived`}
      >
        <line x1={PAD} x2={W - PAD} y1={H - PAD} y2={H - PAD} stroke="#2a2a2a" strokeWidth={1} />
        <text x={PAD} y={9} fontSize={8} fill="#8a8a8a">
          {Math.round(max)}
        </text>
        <polyline
          points={line("baseline")}
          fill="none"
          stroke={SERIES.baseline.color}
          strokeWidth={2}
          strokeDasharray="3 2"
        />
        <polyline
          points={line("predicted")}
          fill="none"
          stroke={SERIES.predicted.color}
          strokeWidth={2}
          strokeLinejoin="round"
        />
        {shown.map((p) =>
          p.actual === null ? null : (
            <circle
              key={p.t}
              cx={x(p.t)}
              cy={y(p.actual)}
              r={2}
              fill={SERIES.actual.color}
              stroke="#101010"
              strokeWidth={1}
            />
          ),
        )}
        <line x1={x(tMs)} x2={x(tMs)} y1={PAD} y2={H - PAD} stroke="#6e6e6e" strokeWidth={1} />
        {hover !== null && points[hover] && (
          <line
            x1={x(points[hover]!.t)}
            x2={x(points[hover]!.t)}
            y1={PAD}
            y2={H - PAD}
            stroke="#e6e6e6"
            strokeWidth={1}
            strokeDasharray="2 2"
          />
        )}
      </svg>
    </Card>
  );
}

// The forecaster at work (spec §5.10): each class's predicted arrivals for the next 30
// minutes at every WMS export tick, beside the moving average it must beat, and what then
// arrived once its 30 minutes have passed.
export function ForecastStrip({ forecasts, durationMs, tMs, shiftStart }: Props) {
  const classes = forecastClasses(forecasts);
  return (
    <section className="mb-3" data-testid="forecast-strip">
      <div className="mb-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px]">
        <span>Task arrivals in the next 30 minutes, by class:</span>
        {(Object.keys(SERIES) as (keyof typeof SERIES)[]).map((k) => (
          <span key={k} className="inline-flex items-center gap-1">
            <Swatch series={k} />
            {SERIES[k].label}
          </span>
        ))}
      </div>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
        {classes.map((cls) => (
          <Multiple
            key={cls}
            cls={cls}
            points={forecastSeries(forecasts, cls, tMs)}
            durationMs={durationMs}
            tMs={tMs}
            shiftStart={shiftStart}
          />
        ))}
      </div>
    </section>
  );
}
