import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { flowCurve, type ModelsManifest } from "./model";

const W = 300;
const H = 120;
const LEFT = 30;
const BOTTOM = 18;
const TOP = 10;

// The measured flow-density curve (spec §5.7): picks an hour per aisle against the people on
// foot in it, from FIFO runs, with the cap where it peaks and the cap the tuning chose.
export function FlowCard({ models }: { models: ModelsManifest }) {
  const curve = flowCurve(models);
  if (!curve || curve.points.length === 0) return null;
  const { points, kMeasured, kTuned } = curve;
  const minPeople = Math.min(...points.map((p) => p.people));
  const maxPeople = Math.max(...points.map((p) => p.people), kTuned ?? 0);
  const maxRate = Math.max(1, ...points.map((p) => p.picksPerHour));
  // One band per level of people, each point at its band's middle.
  const x = (people: number) => LEFT + ((people - minPeople + 0.5) / (maxPeople - minPeople + 1)) * (W - LEFT - 6);
  const y = (rate: number) => H - BOTTOM - (rate / maxRate) * (H - BOTTOM - TOP);
  const rule = (k: number | null, label: string, dash?: string) =>
    k === null ? null : (
      <g>
        <line x1={x(k)} x2={x(k)} y1={TOP} y2={H - BOTTOM} stroke="#8a8a8a" strokeWidth={1} strokeDasharray={dash} />
        <text x={x(k) + 3} y={TOP + 8} fontSize={9} fill="#a3a3a3">
          {label}
        </text>
      </g>
    );
  return (
    <Card data-testid="flow-card">
      <CardHeader>
        <CardTitle>Picks an hour per aisle, by people in it</CardTitle>
        <span className="text-[11px]">{curve.scenario}, FIFO runs</span>
      </CardHeader>
      <CardContent className="text-xs">
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Flow against density, measured">
          <line x1={LEFT} x2={W - 6} y1={H - BOTTOM} y2={H - BOTTOM} stroke="#2a2a2a" />
          <text x={LEFT - 4} y={y(maxRate) + 3} fontSize={9} fill="#8a8a8a" textAnchor="end">
            {Math.round(maxRate)}
          </text>
          <polyline
            points={points.map((p) => `${x(p.people)},${y(p.picksPerHour)}`).join(" ")}
            fill="none"
            stroke="#338ced"
            strokeWidth={2}
            strokeLinejoin="round"
          />
          {points.map((p) => (
            <g key={p.people}>
              <circle cx={x(p.people)} cy={y(p.picksPerHour)} r={4} fill="#338ced" stroke="#101010" strokeWidth={2}>
                <title>{`${p.people} on foot: ${p.picksPerHour.toFixed(1)} picks an hour`}</title>
              </circle>
              <text x={x(p.people)} y={H - 4} fontSize={9} fill="#8a8a8a" textAnchor="middle">
                {p.people}
              </text>
            </g>
          ))}
          {rule(kMeasured, `peak ${kMeasured}`)}
          {kTuned !== kMeasured && rule(kTuned, `tuned k* ${kTuned}`, "3 2")}
        </svg>
        <p className="mt-1 text-[11px]">
          Flow peaks at {kMeasured ?? "n/a"} people
          {kTuned !== null && `; the tuning set the cap k* to ${kTuned}`}. In simulation, synthetic data.
        </p>
      </CardContent>
    </Card>
  );
}
