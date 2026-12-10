import { Button } from "@/components/ui/button";
import { IconButton } from "@/components/ui/icon-button";
import { Eyebrow } from "@/components/ui/panel";
import { cn } from "@/lib/utils";
import type { AgentInfo } from "../log/types";
import { formatClock } from "../replay/clock";
import { CLASS_LABEL } from "../replay/feed";
import type { FloorState } from "../replay/floorstate";
import type { Timeline } from "../replay/timeline";
import { reasonFor } from "./model";

interface Props {
  agents: AgentInfo[];
  shiftStart: string;
  floor: FloorState;
  timeline: Timeline;
  agent: string;
  tMs: number;
  following: boolean;
  onClose(): void;
  onFollow(): void;
  onOpenTask(task: string): void;
  className?: string;
}

// Who is driving a vehicle at a time, so clicking a forklift explains its driver.
function personFor(agent: string, agents: AgentInfo[], timeline: Timeline, tMs: number): string {
  if (agents.find((a) => a.id === agent)?.kind === "picker") return agent;
  return agents.find((a) => a.kind === "picker" && timeline.ridingAt(a.id, tMs) === agent)?.id ?? agent;
}

const label = (cls: string) => CLASS_LABEL[cls as keyof typeof CLASS_LABEL] ?? cls;
const n1 = (x: number) => x.toFixed(1);

// Figma's Reason card, floating over the map: why the selected worker got their latest
// task, from the scores the policy logged with it (never recomputed). For Swarmshift, the
// response-threshold sum for the class they took, and the other classes they weighed.
export function ReasonCard({ agents, shiftStart, floor, timeline, agent, tMs, following, onClose, onFollow, onOpenTask, className }: Props) {
  const who = personFor(agent, agents, timeline, tMs);
  const parked = agents.find((a) => a.id === who)?.kind !== "picker";
  const assign = parked ? null : floor.assignAt(who, tMs);
  const task = assign ? floor.tasks.get(assign.task) : undefined;
  const reason = assign ? reasonFor(assign, task?.cls ?? null) : null;
  const chosen = reason?.kind === "threshold" ? (reason.classes.find((c) => c.chosen) ?? null) : null;
  const others = reason?.kind === "threshold" ? reason.classes.filter((c) => !c.chosen) : [];
  return (
    <div
      className={cn("flex w-80 flex-col gap-3 rounded-lg border border-line bg-raised p-4 shadow-elevation-3", className)}
      data-testid="reason-card"
      role="dialog"
      aria-label={`Why ${who} got their task`}
    >
      <div className="flex items-center justify-between">
        <Eyebrow className="text-fg-accent">Why this assignment</Eyebrow>
        <IconButton icon="x" label="Close" onClick={onClose} className="-my-1.5 -mr-1.5" />
      </div>
      {parked && <p className="type-body-13 text-fg-secondary">Nobody is driving {who} now.</p>}
      {!parked && !assign && <p className="type-body-13 text-fg-secondary">{who} has had no task yet.</p>}
      {assign && (
        <>
          <div className="flex flex-col gap-1">
            <h3 className="type-heading-16 text-fg" data-testid="reason-task">
              {who} {"→"} {assign.task}
            </h3>
            <p className="type-mono-12 text-fg-tertiary">
              {formatClock(shiftStart, assign.t)}
              {task && ` · ${label(task.cls)}`} · {assign.policy}
            </p>
          </div>
          <p className="type-body-13 text-fg-secondary" data-testid="reason-text">
            {assign.reason}
          </p>
        </>
      )}
      {chosen && (
        <div className="flex flex-col gap-1 rounded-sm bg-subtle p-3" data-testid={`reason-class-${chosen.cls}`}>
          <p className="type-mono-12 whitespace-pre text-fg-secondary">
            s = {n1(chosen.s)}    θ = {n1(chosen.theta)}
          </p>
          <p className="type-mono-13 text-fg">
            P = s² / (s² + θ²) = {chosen.p.toFixed(2)}
          </p>
        </div>
      )}
      {others.length > 0 && (
        <div className="flex flex-col gap-1.5">
          {others.map((c) => (
            <div key={c.cls} className="flex items-baseline justify-between gap-3" data-testid={`reason-class-${c.cls}`}>
              <span className="type-body-13 text-fg-tertiary">{label(c.cls)}</span>
              <span className="type-mono-12 text-fg">
                s {n1(c.s)} · θ {n1(c.theta)} · P {c.p.toFixed(2)}
              </span>
            </div>
          ))}
        </div>
      )}
      {reason?.kind === "scores" && reason.rows.length > 0 && (
        <div className="flex flex-col gap-1.5">
          {reason.rows.map((r) => (
            <div key={r.name} className="flex items-baseline justify-between gap-3">
              <span className="type-body-13 text-fg-tertiary">{r.name}</span>
              <span className="type-mono-12 text-fg">{r.value.toLocaleString("en-US", { maximumFractionDigits: 2 })}</span>
            </div>
          ))}
        </div>
      )}
      {chosen && (
        <p className="type-body-13 text-fg-tertiary">
          Past θ, P passes a half. Doing a class lowers the worker's θ for it; the others rise.
        </p>
      )}
      <div className="flex gap-2">
        <Button variant="secondary" onClick={onFollow} aria-pressed={following}>
          {following ? "Stop following" : "Follow worker"}
        </Button>
        {assign && (
          <Button variant="ghost" onClick={() => onOpenTask(assign.task)}>
            Open task
          </Button>
        )}
      </div>
    </div>
  );
}
