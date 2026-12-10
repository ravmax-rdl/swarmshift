import type { ForecastEvent } from "../log/types";
import { CLASS_LABEL } from "../replay/feed";
import { forecastClasses } from "./model";

interface Props {
  forecasts: ForecastEvent[];
  tMs: number;
}

// The latest export tick, and the one whose 30 minutes have just run out (its actual
// arrivals are known now).
function ticks(forecasts: ForecastEvent[], tMs: number): { now: ForecastEvent | null; closed: ForecastEvent | null } {
  let now: ForecastEvent | null = null;
  let closed: ForecastEvent | null = null;
  for (const e of forecasts) {
    if (e.t > tMs) break;
    now = e;
    if (e.t + e.horizon_ms <= tMs) closed = e;
  }
  return { now, closed };
}

// Figma's Forecast rows (spec §5.10): each class's predicted arrivals in the next 30 minutes
// (the orange bar), the last hour's average it must beat (the tick), and what arrived in the
// 30 minutes just past (the ring).
export function ForecastStrip({ forecasts, tMs }: Props) {
  const classes = forecastClasses(forecasts);
  const { now, closed } = ticks(forecasts, tMs);
  const max = Math.max(
    1,
    ...forecasts.flatMap((e) => classes.flatMap((c) => [e.predicted[c] ?? 0, e.baseline[c] ?? 0, e.actual[c] ?? 0])),
  );
  const at = (v: number) => `${Math.min(100, (v / max) * 100)}%`;
  return (
    <div className="flex flex-col px-4 py-2" data-testid="forecast-strip">
      {!now && <p className="py-1 type-body-13 text-fg-tertiary">The first forecast comes with the first WMS export.</p>}
      {now &&
        classes.map((cls) => {
          const predicted = now.predicted[cls] ?? 0;
          const baseline = now.baseline[cls] ?? 0;
          const actual = closed ? (closed.actual[cls] ?? 0) : null;
          return (
            <div key={cls} className="flex items-center gap-2.5 py-1.5" data-testid={`forecast-${cls}`}>
              <span className="w-16 shrink-0 truncate type-label-12 text-fg-secondary">
                {CLASS_LABEL[cls as keyof typeof CLASS_LABEL] ?? cls}
              </span>
              <span
                className="relative h-2 flex-1 rounded-[4px] bg-muted"
                role="img"
                aria-label={`${cls}: ${predicted.toFixed(0)} forecast, ${baseline.toFixed(0)} the last hour's average, ${actual === null ? "none" : actual.toFixed(0)} arrived in the last 30 minutes`}
              >
                <span className="absolute inset-y-0 left-0 rounded-[4px] bg-accent" style={{ width: at(predicted) }} />
                <span className="absolute -top-[3px] h-3.5 w-0.5 -translate-x-1/2 bg-fg" style={{ left: at(baseline) }} />
                {actual !== null && (
                  <span
                    className="absolute top-1/2 size-2 -translate-x-1/2 -translate-y-1/2 rounded-full border-[1.5px] border-fg bg-page"
                    style={{ left: at(actual) }}
                  />
                )}
              </span>
              <span className="w-14 shrink-0 text-right type-mono-12 text-fg">
                {predicted.toFixed(0)} / {actual === null ? "–" : actual.toFixed(0)}
              </span>
            </div>
          );
        })}
      <p className="flex flex-wrap gap-x-3 gap-y-1 pt-2 type-mono-12 text-fg-tertiary">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2 w-3 rounded-[2px] bg-accent" />
          forecast
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-3 w-0.5 bg-fg" />
          last hour's average
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="size-2 rounded-full border-[1.5px] border-fg" />
          arrived, last 30 min
        </span>
      </p>
    </div>
  );
}
