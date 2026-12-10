import { flowCaption, flowCurve, type ModelsManifest } from "./model";

const W = 288;
const H = 120;
const LEFT = 30;
const BOTTOM = 18;
const TOP = 12;

// The measured flow-density curve (spec §5.7): picks an hour per aisle against the people on
// foot in it, from FIFO runs, with where it peaks and the cap k* that runs use.
export function FlowCard({ models }: { models: ModelsManifest }) {
  const curve = flowCurve(models);
  if (!curve || curve.points.length === 0) return null;
  const { points, kMeasured, kCap } = curve;
  const minPeople = Math.min(...points.map((p) => p.people));
  const maxPeople = Math.max(...points.map((p) => p.people), kCap ?? 0);
  const maxRate = Math.max(1, ...points.map((p) => p.picksPerHour));
  // One band per level of people, each point at its band's middle.
  const x = (people: number) => LEFT + ((people - minPeople + 0.5) / (maxPeople - minPeople + 1)) * (W - LEFT - 6);
  const y = (rate: number) => H - BOTTOM - (rate / maxRate) * (H - BOTTOM - TOP);
  // Labels sit low in the plot, where the rising curve is not: its peak is always at the top.
  // The cap's label is a row above the peak's, so the two clear each other when k is adjacent.
  const rule = (k: number | null, label: string, row: number, dash?: string) =>
    k === null ? null : (
      <g>
        <line
          x1={x(k)}
          x2={x(k)}
          y1={TOP - 4}
          y2={H - BOTTOM}
          stroke="var(--ss-border-strong)"
          strokeDasharray={dash}
        />
        <text x={x(k) + 4} y={H - BOTTOM - 4 - row * 12} className="fill-fg-tertiary type-mono-12" fontSize={10}>
          {label}
        </text>
      </g>
    );
  return (
    <div className="flex flex-col gap-2 px-4 py-3" data-testid="flow-card">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Flow against density, measured">
        <line x1={LEFT} x2={W - 6} y1={H - BOTTOM} y2={H - BOTTOM} stroke="var(--ss-border-default)" />
        <text x={LEFT - 6} y={y(maxRate) + 3} fontSize={10} textAnchor="end" className="fill-fg-tertiary font-mono">
          {Math.round(maxRate)}
        </text>
        <polyline
          points={points.map((p) => `${x(p.people)},${y(p.picksPerHour)}`).join(" ")}
          fill="none"
          stroke="var(--ss-viz-series-2)"
          strokeWidth={2}
          strokeLinejoin="round"
        />
        {points.map((p) => (
          <g key={p.people}>
            <circle
              cx={x(p.people)}
              cy={y(p.picksPerHour)}
              r={3.5}
              fill={p.people === kMeasured ? "var(--ss-accent-default)" : "var(--ss-viz-series-2)"}
              stroke="var(--ss-bg-default)"
              strokeWidth={1.5}
            >
              <title>{`${p.people} on foot: ${p.picksPerHour.toFixed(1)} picks an hour`}</title>
            </circle>
            <text x={x(p.people)} y={H - 4} fontSize={10} textAnchor="middle" className="fill-fg-tertiary font-mono">
              {p.people}
            </text>
          </g>
        ))}
        {rule(kMeasured, `peak ${kMeasured}`, 0)}
        {kCap !== kMeasured && rule(kCap, `cap k* ${kCap}`, 1, "3 2")}
      </svg>
      <p className="type-body-13 text-fg-tertiary">{flowCaption(curve)}</p>
    </div>
  );
}
