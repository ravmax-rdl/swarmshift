import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { IconButton } from "@/components/ui/icon-button";
import { Segmented } from "@/components/ui/segmented";
import { Tooltip } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import { LogoLockup, LogoMark } from "./components/Logo";
import { Icon } from "./components/ui/icon";
import { setTheme, useTheme } from "./design/theme";
import { POLICY_NAME } from "./design/tokens";
import type { RunInfo } from "./source";

export type View = "replay" | "board" | "scene";

interface Props {
  view: View;
  scene?: string | null; // the director scene's title
  runs: RunInfo[];
  current?: { scenario: string; policy: string; seed: number; notes: string } | null;
  runSimulation?: { asleep: boolean; onClick(): void } | null; // when a run server is configured
}

const POLICY_ORDER = ["swarmshift", "fifo", "greedy", "hungarian"];
const base = (r: { scenario: string; policy: string; seed: number }) => `${r.scenario}-${r.policy}-${r.seed}`;

// A native select dressed as Figma's ghost Small button with a chevron.
function GhostPicker({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: { value: string; label: string }[];
  onChange(value: string): void;
}) {
  return (
    <span className="relative inline-flex">
      <select
        aria-label={label}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="h-7 cursor-pointer appearance-none rounded-sm bg-transparent py-0 pr-8 pl-3 type-label-12 text-fg-secondary outline-none transition-colors hover:bg-hover hover:text-fg focus-visible:shadow-focus"
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
      <Icon name="chevron-down" className="pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 text-fg-secondary" />
    </span>
  );
}

// Figma's Top bar: the lockup and the view; on a replay, the run's scenario, seed and
// policy, each switching to the base run that has them; the theme; and Run simulation.
export function TopBar({ view, scene, runs, current, runSimulation }: Props) {
  const theme = useTheme();
  const go = (id: string) => {
    window.location.search = `?run=${encodeURIComponent(id)}`;
  };
  const baseRuns = runs.filter((r) => r.id === base(r));
  const scenarios = [...new Set(runs.map((r) => r.scenario))].sort();
  const seeds = current
    ? [...new Set(baseRuns.filter((r) => r.scenario === current.scenario).map((r) => r.seed))].sort((a, b) => a - b)
    : [];
  const policies = current
    ? baseRuns
        .filter((r) => r.scenario === current.scenario && r.seed === current.seed)
        .map((r) => r.policy)
        .sort((a, b) => POLICY_ORDER.indexOf(a) - POLICY_ORDER.indexOf(b))
    : [];
  // The run to open for a choice: the base run with it, keeping the rest where it can.
  const find = (want: Partial<{ scenario: string; seed: number; policy: string }>) => {
    if (!current) return undefined;
    const target = { scenario: current.scenario, seed: current.seed, policy: current.policy, ...want };
    return (
      baseRuns.find((r) => r.id === base(target)) ??
      baseRuns.find((r) => r.scenario === target.scenario && r.seed === target.seed) ??
      baseRuns.find((r) => r.scenario === target.scenario)
    );
  };
  const pickPolicy = (p: string) => {
    const run = find({ policy: p });
    if (run) go(run.id);
  };
  const runPickers = view === "replay" && current && (
    <>
      <GhostPicker
        label="Scenario"
        value={current.scenario}
        options={(scenarios.includes(current.scenario) ? scenarios : [current.scenario, ...scenarios]).map((s) => ({
          value: s,
          label: `Scenario: ${s}${s === current.scenario ? current.notes : ""}`,
        }))}
        onChange={(s) => {
          const run = find({ scenario: s });
          if (run) go(run.id);
        }}
      />
      <GhostPicker
        label="Seed"
        value={String(current.seed)}
        options={(seeds.includes(current.seed) ? seeds : [current.seed, ...seeds]).map((s) => ({
          value: String(s),
          label: `Seed ${String(s).padStart(2, "0")}`,
        }))}
        onChange={(s) => {
          const run = find({ seed: Number(s) });
          if (run) go(run.id);
        }}
      />
      {policies.length > 1 && (
        // Below xl the policy is a picker like the others; the segmented control needs room.
        <span className="xl:hidden">
          <GhostPicker
            label="Policy"
            value={current.policy}
            options={policies.map((p) => ({ value: p, label: `Policy: ${POLICY_NAME[p] ?? p}` }))}
            onChange={pickPolicy}
          />
        </span>
      )}
    </>
  );
  // Figma's Top bar. Under lg the run's pickers drop to a second row that scrolls sideways.
  return (
    <header className="flex shrink-0 flex-wrap items-center gap-x-3 border-b border-line bg-page px-3 md:px-4">
      <div className="flex h-12 min-w-0 flex-1 items-center gap-3">
        <h1 className="contents">
          <span className="hidden sm:contents">
            <LogoLockup />
          </span>
          <span className="contents sm:hidden" aria-label="Swarmshift">
            <LogoMark />
          </span>
        </h1>
        <Segmented
          label="View"
          value={view === "scene" ? null : view}
          segments={[
            { value: "replay", label: "Replay" },
            { value: "board", label: "KPI board" },
          ]}
          onChange={(v) => {
            window.location.search = v === "board" ? "?view=board" : "";
          }}
        />
        {view === "scene" && scene && (
          <Badge tone="outline" className="min-w-0 truncate" data-testid="scene-title">
            {scene}
          </Badge>
        )}
        {runPickers && (
          <div className="hidden min-w-0 items-center gap-1 lg:flex">
            <span className="mr-2 type-body-14 text-fg-disabled" aria-hidden>
              /
            </span>
            {runPickers}
          </div>
        )}
        <div className="flex-1" />
        {view === "replay" && current && policies.length > 1 && (
          <div className="hidden items-center gap-3 xl:flex">
            <span className="type-label-12 text-fg-tertiary">Policy</span>
            <Segmented
              label="Policy"
              value={current.notes ? null : current.policy}
              segments={policies.map((p) => ({ value: p, label: POLICY_NAME[p] ?? p }))}
              onChange={pickPolicy}
            />
          </div>
        )}
        <IconButton
          icon={theme === "dark" ? "sun" : "moon"}
          label={theme === "dark" ? "Light theme" : "Dark theme"}
          onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
        />
        {runSimulation && (
          <Tooltip text={runSimulation.asleep ? "Waking the run server. Saved runs still play." : "Simulate a new shift"} align="end">
            <Button
              variant="accent"
              leading="play"
              aria-label="Run simulation"
              onClick={runSimulation.onClick}
              className={cn("px-2.5 sm:px-3", runSimulation.asleep && "opacity-60")}
            >
              <span className="hidden sm:inline">Run simulation</span>
            </Button>
          </Tooltip>
        )}
      </div>
      {runPickers && (
        <div className="-mx-3 flex h-10 w-[calc(100%+1.5rem)] items-center gap-1 overflow-x-auto border-t border-line-subtle px-2 md:-mx-4 md:w-[calc(100%+2rem)] lg:hidden">
          {runPickers}
        </div>
      )}
    </header>
  );
}
