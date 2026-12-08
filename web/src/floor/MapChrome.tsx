import { Badge } from "@/components/ui/badge";
import { IconButton } from "@/components/ui/icon-button";
import { Segmented } from "@/components/ui/segmented";
import { cn } from "@/lib/utils";
import { POLICY_NAME } from "../design/tokens";
import type { RunLog } from "../log/types";
import { runNotes } from "../replay/label";

export type MapMode = "map" | "heat" | "split";

interface ToolbarProps {
  mode: MapMode;
  canSplit: boolean;
  legend: boolean;
  onMode(mode: MapMode): void;
  onLegend(): void;
  onBranch?: () => void; // set when this run can be branched
}

// Figma's Map toolbar: what the lanes show (who is in them now, or the shift's heat), split
// against another run, the legend, and a new branch from the paused moment.
export function MapToolbar({ mode, canSplit, legend, onMode, onLegend, onBranch }: ToolbarProps) {
  return (
    <div className="flex items-center gap-2">
      <Segmented
        label="Map view"
        value={mode}
        segments={[
          { value: "map", label: "Map" },
          { value: "heat", label: "Heat", title: "Lanes by the share of the shift so far at the cap" },
          { value: "split", label: "Split", disabled: !canSplit && mode !== "split", title: "Beside another policy on the same seed" },
        ]}
        onChange={onMode}
        className="bg-raised shadow-elevation-1"
      />
      <IconButton icon="layers" label={legend ? "Hide the legend" : "Show the legend"} variant={legend ? "active" : "secondary"} onClick={onLegend} />
      {onBranch && <IconButton icon="plus" label="Try another call from here" variant="secondary" onClick={onBranch} />}
    </div>
  );
}

// "peak · seed 0 · orders 130%": the run, less its policy (the pane label names it).
export function runText(log: RunLog): string {
  const { run, params } = log.header;
  return `${run.scenario} · seed ${run.seed}${runNotes(params)}`;
}

// "peak · swarmshift · seed 0 · orders 130%": the run in full.
export function runLabel(log: RunLog): string {
  const { run, params } = log.header;
  return `${run.scenario} · ${run.policy} · seed ${run.seed}${runNotes(params)}`;
}

// Figma's "Simulated data" badge, top right of the map, naming the run on it.
export function SimBadge({ log, className }: { log: RunLog; className?: string }) {
  return (
    <Badge tone="outline" dot className={cn("bg-raised", className)}>
      Simulated data · <span data-testid="run-label">{runLabel(log)}</span>
    </Badge>
  );
}

// Figma's Pane label: the policy's swatch and name, and the run.
export function PaneLabel({ log, className }: { log: RunLog; className?: string }) {
  const policy = log.header.run.policy;
  return (
    <div className={cn("inline-flex items-center gap-2 rounded-sm border border-line-subtle bg-raised py-1.5 pr-3 pl-2.5", className)}>
      <span className="size-2.5 shrink-0 rounded-[2px]" style={{ background: `var(--ss-viz-policy-${policy}, var(--ss-viz-series-2))` }} />
      <span className="type-label-13 text-fg" data-testid="pane-policy">
        {POLICY_NAME[policy] ?? policy}
      </span>
      <span className="type-mono-12 text-fg-tertiary" data-testid="run-label">
        {runText(log)}
      </span>
    </div>
  );
}

// Figma's compare pane stats: the KPIs so far under each pane.
export function PaneStats({ stats }: { stats: { label: string; value: string }[] }) {
  return (
    <dl className="flex gap-5">
      {stats.map((s) => (
        <div key={s.label} className="flex flex-col gap-1">
          <dt className="type-mono-12 text-fg-tertiary uppercase">{s.label}</dt>
          <dd className="type-heading-16 text-fg">{s.value}</dd>
        </div>
      ))}
    </dl>
  );
}
