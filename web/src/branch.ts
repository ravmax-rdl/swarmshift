// Branching a run (spec §5.9): the run on screen asked for again with one more supervisor
// override, from a paused moment. The API remakes the run from its settings, so only runs it
// can remake are offered: not imported orders, nor scaled task times or staffing.
import type { RunHeader } from "./log/types";
import { formatClock } from "./replay/clock";
import { currentRun, type RunRequest } from "./runs";

export const MAX_OVERRIDES = 20; // spec §5.9; the API refuses more
export const DRAG_TYPE = "application/x-swarmshift"; // a task or vehicle dragged onto the floor
export type Override = Record<string, string>; // as the log header lists them

export type BranchRequest = RunRequest & { overrides: Override[] };

export function branchRequest(header: RunHeader, override: Override): BranchRequest | { refused: string } {
  const p = header.params;
  if (p?.orders_file) return { refused: "This run's orders came from an imported file the run server doesn't have." };
  if (p?.task_time_pct != null || p?.staff_pct != null) {
    return { refused: "This run scales task times or staffing, which the run server can't set." };
  }
  // The scenario's own overrides are among these; the API applies each once.
  const overrides = [...(p?.overrides ?? []), override];
  if (overrides.length > MAX_OVERRIDES) return { refused: `A run takes at most ${MAX_OVERRIDES} overrides.` };
  return { ...currentRun(header), overrides };
}

// Overrides name a minute. The paused one works if the task was in the WMS before it (a task
// that appears at the override's moment isn't in it yet); otherwise the next minute.
export function overrideMinute(shiftStart: string, tMs: number, visibleMs: number): { clock: string; atMs: number } {
  const minute = Math.floor(tMs / 60_000) * 60_000;
  const atMs = visibleMs < minute ? minute : minute + 60_000;
  return { clock: formatClock(shiftStart, atMs).slice(0, 5), atMs };
}
