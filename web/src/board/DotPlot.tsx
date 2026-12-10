import { AxisBottom, AxisLeft } from "@visx/axis";
import { Group } from "@visx/group";
import { scaleBand, scaleLinear } from "@visx/scale";
import { useLayoutEffect, useRef, useState } from "react";
import type { MetricInfo } from "../grid/types";
import { formatValue, type SeedPoint } from "./model";

const H = 240;
const M = { top: 12, right: 16, bottom: 28, left: 72 };
// Design tokens, so the plot follows the theme: grey seeds, the focus policy in orange.
const INK = {
  axis: "var(--ss-border-default)",
  text: "var(--ss-text-tertiary)",
  dot: "var(--ss-viz-series-3)",
  focus: "var(--ss-accent-default)",
  mean: "var(--ss-text-primary)",
  surface: "var(--ss-bg-default)",
  tip: "var(--ss-bg-inverse)",
  tipText: "var(--ss-text-inverse)",
};
const MONO = "Geist Mono Variable, ui-monospace, monospace";

interface Props {
  points: SeedPoint[];
  policies: string[];
  info: MetricInfo;
  focus?: string; // the policy drawn in the accent colour
  tickLabel?(policy: string): string; // its name on the axis, when shorter than the policy's
}

// One dot per seed for each policy, seeds side by side in order, with a bar at the mean.
// Hovering a dot names its seed and value.
export function DotPlot({ points, policies, info, focus = "swarmshift", tickLabel }: Props) {
  const [hover, setHover] = useState<SeedPoint | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const [W, setW] = useState(640);
  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    const observer = new ResizeObserver(() => setW(Math.max(320, el.clientWidth)));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  const values = points.map((p) => p.value);
  const lo = Math.min(0, ...values);
  const hi = Math.max(...values, info.unit === "share" ? 1 : 0);
  const x = scaleBand({ domain: policies, range: [M.left, W - M.right], padding: 0.25 });
  const y = scaleLinear({ domain: [lo, hi || 1], range: [H - M.bottom, M.top], nice: true });
  const seeds = [...new Set(points.map((p) => p.seed))].sort((a, b) => a - b);
  const step = Math.min(10, x.bandwidth() / Math.max(1, seeds.length));
  const cx = (p: SeedPoint) =>
    (x(p.policy) ?? 0) + x.bandwidth() / 2 + (seeds.indexOf(p.seed) - (seeds.length - 1) / 2) * step;
  const tick = (v: { valueOf(): number }) =>
    info.unit === "share" ? `${Math.round(v.valueOf() * 100)}%` : v.valueOf().toLocaleString("en-US");
  return (
    <div ref={box} className="w-full">
      <svg width={W} height={H} role="img" aria-label={`${info.label} by policy, one dot per seed`}>
        <AxisLeft
          scale={y}
          left={M.left}
          numTicks={5}
          stroke={INK.axis}
          tickStroke={INK.axis}
          tickFormat={tick}
          tickLabelProps={{ fill: INK.text, fontSize: 11, fontFamily: MONO }}
        />
        <AxisBottom
          scale={x}
          top={H - M.bottom}
          tickFormat={tickLabel}
          stroke={INK.axis}
          tickStroke={INK.axis}
          tickLabelProps={{ fill: INK.text, fontSize: 12, fontFamily: MONO }}
        />
        {policies.map((policy) => {
          const mine = points.filter((p) => p.policy === policy);
          if (!mine.length) return null;
          const mean = mine.reduce((sum, p) => sum + p.value, 0) / mine.length;
          const mid = (x(policy) ?? 0) + x.bandwidth() / 2;
          const half = (seeds.length * step) / 2 + 6;
          return (
            <line
              key={policy}
              x1={mid - half}
              x2={mid + half}
              y1={y(mean)}
              y2={y(mean)}
              stroke={INK.mean}
              strokeWidth={2}
              strokeLinecap="round"
            />
          );
        })}
        <Group>
          {points.map((p) => (
            <circle
              key={`${p.policy}-${p.seed}`}
              cx={cx(p)}
              cy={y(p.value)}
              r={4}
              fill={p.policy === focus ? INK.focus : INK.dot}
              stroke={INK.surface}
              strokeWidth={2}
              onMouseEnter={() => setHover(p)}
              onMouseLeave={() => setHover(null)}
            />
          ))}
        </Group>
        {hover && (
          <g
            transform={`translate(${Math.min(cx(hover) + 8, W - 150)},${Math.max(y(hover.value) - 30, 4)})`}
            pointerEvents="none"
          >
            <rect width={142} height={24} rx={6} fill={INK.tip} />
            <text x={8} y={16} fill={INK.tipText} fontSize={12} fontFamily={MONO}>
              seed {hover.seed}: {formatValue(hover.value, info)}
            </text>
          </g>
        )}
      </svg>
    </div>
  );
}
