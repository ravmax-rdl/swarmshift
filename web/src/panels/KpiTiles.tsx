import { Card } from "@/components/ui/card";
import { Icon } from "@/components/ui/icon";
import { Eyebrow } from "@/components/ui/panel";
import { Tooltip } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import type { KpiEvent } from "../log/types";
import { type KpiKey, kpiTiles, sparkPoints } from "./model";

interface Props {
  series: KpiEvent[];
  fifo: KpiEvent[] | null; // FIFO on the same seed, when this run isn't FIFO and that run is here
  policy: string;
  durationMs: number;
  tMs: number;
}

const lastBy = (series: KpiEvent[], tMs: number) => {
  let found: KpiEvent | null = null;
  for (const e of series) {
    if (e.t > tMs) break;
    found = e;
  }
  return found;
};

// The run's line (its policy's colour) over FIFO's dashed baseline, so far, on the whole
// shift's scale so the line doesn't rescale as the replay plays.
function Sparkline({ k, series, fifo, policy, durationMs, tMs }: Omit<Props, "series"> & { k: KpiKey; series: KpiEvent[] }) {
  const run = sparkPoints(series, k, tMs);
  const base = fifo ? sparkPoints(fifo, k, tMs) : [];
  const all = [...sparkPoints(series, k, Infinity), ...(fifo ? sparkPoints(fifo, k, Infinity) : [])];
  if (run.length < 2) return <div className="h-8" />;
  const lo = Math.min(...all.map((p) => p.v));
  const hi = Math.max(lo + 1, ...all.map((p) => p.v));
  const x = (t: number) => (t / Math.max(1, durationMs)) * 100;
  const y = (v: number) => 30 - ((v - lo) / (hi - lo)) * 28;
  const line = (points: { t: number; v: number }[]) => points.map((p) => `${x(p.t)},${y(p.v)}`).join(" ");
  return (
    <svg viewBox="0 0 100 32" preserveAspectRatio="none" className="h-8 w-full" aria-hidden>
      {base.length > 1 && (
        <polyline
          points={line(base)}
          fill="none"
          stroke="var(--ss-viz-series-3)"
          strokeWidth={1.5}
          strokeDasharray="3 3"
          vectorEffect="non-scaling-stroke"
        />
      )}
      <polyline
        points={line(run)}
        fill="none"
        stroke={`var(--ss-viz-policy-${policy}, var(--ss-viz-series-2))`}
        strokeWidth={2}
        strokeLinejoin="round"
        strokeLinecap="round"
        vectorEffect="non-scaling-stroke"
      />
    </svg>
  );
}

// Figma's KPI tile, one per Round 2 target: the value so far, the change against FIFO on the
// same seed at the same moment, the target's goal, and the sparkline.
export function KpiTiles(props: Props) {
  const { series, fifo, tMs } = props;
  const tiles = kpiTiles(lastBy(series, tMs), fifo ? lastBy(fifo, tMs) : null);
  return (
    <div className="flex flex-col gap-3 p-4" data-testid="kpi-tiles">
      {tiles.map((t) => (
        <Card key={t.key} className="flex flex-col gap-3 p-4" data-testid={`kpi-${t.key}`}>
          <div className="flex items-center justify-between gap-2">
            <Eyebrow>{t.label}</Eyebrow>
            <Tooltip text={t.info} align="end">
              <span tabIndex={0} aria-label={t.info} className="inline-flex text-fg-tertiary outline-none">
                <Icon name="info" size={14} />
              </span>
            </Tooltip>
          </div>
          <div className="flex items-baseline gap-1.5">
            <span className="type-data-40 text-fg">{t.value}</span>
            {t.unit && <span className="type-mono-13 text-fg-tertiary">{t.unit}</span>}
          </div>
          <div className="flex flex-wrap items-center gap-x-1.5 type-mono-12">
            {t.delta !== null ? (
              <span
                className={cn(
                  "inline-flex items-center gap-1",
                  t.better === true && "text-fg-success",
                  t.better === false && "text-fg-danger",
                  t.better === null && "text-fg-secondary",
                )}
              >
                {t.better !== null && <Icon name={t.delta.startsWith("+") ? "trend-up" : "trend-down"} size={14} />}
                {t.delta} vs FIFO
              </span>
            ) : (
              t.note && <span className="text-fg-secondary">{t.note}</span>
            )}
            <span className="text-fg-tertiary">
              {(t.delta !== null || t.note) && "· "}
              {t.goal}
            </span>
          </div>
          <Sparkline k={t.key} {...props} />
        </Card>
      ))}
    </div>
  );
}
