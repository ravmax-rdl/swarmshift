import type { ReactNode } from "react";
import { Tile } from "@/components/ui/card";
import { cn } from "@/lib/utils";

export type RunState = "queued" | "running" | "done" | "asleep" | "failed";

const BAR: Record<RunState, string> = {
  queued: "w-1/6 bg-fg-tertiary",
  running: "w-1/3 bg-accent animate-indeterminate",
  done: "w-full bg-success",
  asleep: "w-1/4 bg-warn animate-pulse",
  failed: "w-full bg-danger",
};

// Figma's Run status: where a requested run is, with a thin bar. The server doesn't report
// how far a simulation has got, so running is an indeterminate bar.
export function RunStatus({ state, children, className }: { state: RunState; children: ReactNode; className?: string }) {
  return (
    <Tile className={cn("flex flex-col gap-2", className)} role="status" data-state={state}>
      <p className={cn("type-body-13", state === "failed" ? "text-fg-danger" : "text-fg")}>{children}</p>
      <span className="relative h-[3px] overflow-hidden rounded-full bg-muted" aria-hidden>
        <span className={cn("absolute inset-y-0 left-0 rounded-full", BAR[state])} />
      </span>
    </Tile>
  );
}
