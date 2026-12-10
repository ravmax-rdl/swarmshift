import { Card } from "@/components/ui/card";
import { Eyebrow } from "@/components/ui/panel";
import { cn } from "@/lib/utils";
import type { AgentState } from "../replay/timeline";

// Figma's Agent status: an 8 px dot (or ring) and its name. The floor draws each state in
// the same colour (floorPalette).
export const STATUSES: { state: AgentState[]; label: string; dot: string }[] = [
  { state: ["idle"], label: "Idle", dot: "bg-viz-agent-idle" },
  { state: ["moving"], label: "Travelling", dot: "bg-viz-agent" },
  { state: ["picking", "handling"], label: "Picking", dot: "bg-accent" },
  { state: ["waiting"], label: "Waiting", dot: "border-[1.5px] border-accent" },
  { state: ["blocked"], label: "Blocked", dot: "bg-danger" },
  { state: ["searching"], label: "Searching", dot: "bg-warn" },
  { state: ["break"], label: "On break", dot: "border-[1.5px] border-line-strong" },
  { state: ["down"], label: "Down", dot: "border-[1.5px] border-danger" },
];

export function StatusDot({ className }: { className: string }) {
  return <span aria-hidden className={cn("inline-block size-2 shrink-0 rounded-full", className)} />;
}

const HEAT = ["bg-heat-1", "bg-heat-2", "bg-heat-3", "bg-heat-4"];

interface Props {
  kStar: string;
  counts?: Map<AgentState, number> | null; // agents in each state now; none in split view
  agentCount?: string | null; // "31 agents · 3 absent"
  heat?: boolean; // lanes show the shift's share at the cap, not who is in them now
  flags?: boolean;
  compact?: boolean; // a split pane's legend: the states on the floor and the lane ramp only
  className?: string;
}

// What the floor's marks mean, with how many agents are in each state now. Text stays grey;
// the swatch beside it carries the colour.
export function Legend({ kStar, counts = null, agentCount = null, heat = false, flags = false, compact = false, className }: Props) {
  // Figma's five states always; searching, on break and down when someone is in them.
  const shown = STATUSES.filter(
    (s) => !counts || s.state.some((st) => (counts.get(st) ?? 0) > 0) || ["idle", "moving", "picking", "waiting", "blocked"].includes(s.state[0]!),
  );
  const ramp = (
    <span className="inline-flex items-center gap-2">
      {heat ? "Share of the shift at the cap" : compact ? "Congestion" : `Congestion, to the cap of ${kStar}`}
      <span className="flex gap-1">
        {HEAT.map((h) => (
          <span key={h} className={cn("h-2 w-5 rounded-[2px]", h)} />
        ))}
      </span>
    </span>
  );
  if (compact)
    return (
      <Card className={cn("flex flex-col gap-1.5 px-2.5 py-2 shadow-elevation-1", className)} data-testid="legend">
        <Eyebrow>Legend</Eyebrow>
        <div className="flex flex-wrap gap-x-3 gap-y-0.5 type-label-12 text-fg-secondary">
          {shown.map((s) => (
            <span key={s.label} className="inline-flex items-center gap-1.5">
              <StatusDot className={s.dot} />
              {s.label}
            </span>
          ))}
        </div>
        <div className="type-label-12 text-fg-secondary">{ramp}</div>
      </Card>
    );
  return (
    <Card className={cn("flex flex-col gap-2 p-3 shadow-elevation-1", className)} data-testid="legend">
      <div className="flex items-center justify-between gap-4">
        <Eyebrow>Legend</Eyebrow>
        {agentCount && (
          <span className="type-mono-12 text-fg-tertiary" data-testid="agent-count">
            {agentCount}
          </span>
        )}
      </div>
      <div className="flex flex-wrap gap-x-3.5 gap-y-1">
        {shown.map((s) => (
          <span key={s.label} className="inline-flex items-center gap-2 type-label-12 text-fg-secondary">
            <StatusDot className={s.dot} />
            {s.label}
            {counts && (
              <span className="type-mono-12 text-fg-tertiary">{s.state.reduce((n, st) => n + (counts.get(st) ?? 0), 0)}</span>
            )}
          </span>
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-x-3.5 gap-y-1 type-label-12 text-fg-secondary">
        {ramp}
        <span className="inline-flex items-center gap-2">
          <span className="h-2 w-5 rounded-[2px] border border-accent bg-accent-subtle" />
          Gated
        </span>
        <span className="inline-flex items-center gap-2">
          <span className="h-2 w-5 rounded-[2px] border border-gate-truck bg-warn-subtle" />
          Truck inside
        </span>
        <span className="inline-flex items-center gap-2">
          <span className="size-2 rotate-45 bg-fg-secondary" />
          Task waiting
        </span>
        {flags && (
          <span className="inline-flex items-center gap-2">
            <span className="size-2.5 rounded-full border-2 border-danger" />
            Flagged scan's face
          </span>
        )}
      </div>
    </Card>
  );
}
