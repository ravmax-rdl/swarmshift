import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { PanelHeader } from "@/components/ui/panel";
import { cn } from "@/lib/utils";
import { DRAG_TYPE } from "../branch";
import type { TaskInfo } from "../replay/floorstate";
import { CLASS_LABEL, type DispatchRow, formatAge } from "../replay/feed";

interface Props {
  assigned: DispatchRow[];
  waiting: DispatchRow[];
  selected: string | null; // the selected worker
  draggable: boolean; // waiting tasks can be dropped on a worker to branch the run
  onPick(agent: string): void;
  className?: string;
}

const SHOWN = 60; // waiting rows listed; the oldest first

// Figma's Dispatcher row. A call the policy made shows who got the task and, for Swarmshift,
// the P it was given with; a waiting task shows how long the WMS has held it.
function Row({ row, selected, draggable, onPick }: { row: DispatchRow; selected: boolean; draggable: boolean; onPick(agent: string): void }) {
  const { task, agent, p, ageMs } = row;
  const content = (
    <>
      <span className="flex min-w-0 flex-1 flex-col">
        <span className="flex items-center gap-1.5">
          <span className="type-mono-13 text-fg">{task.id}</span>
          <Badge tone={selected ? "accent" : "neutral"}>{CLASS_LABEL[task.cls]}</Badge>
        </span>
        <span className="truncate type-mono-12 text-fg-tertiary">
          {agent === null ? "waiting" : `→ ${agent}`} · age {formatAge(ageMs)}
        </span>
      </span>
      {p !== null && (
        <span className="flex shrink-0 flex-col items-end gap-1.5">
          <span className={cn("type-mono-12", selected ? "text-fg-accent" : "text-fg-secondary")}>P {p.toFixed(2)}</span>
          <span className="h-1 w-14 overflow-hidden rounded-[2px] bg-viz-grid">
            <span className={cn("block h-full", selected ? "bg-accent" : "bg-viz-agent")} style={{ width: `${Math.round(p * 100)}%` }} />
          </span>
        </span>
      )}
    </>
  );
  const base = cn(
    "flex min-h-11 w-full items-center gap-3 border-b border-line-subtle py-[5px] pr-4 text-left",
    selected ? "border-l-2 border-l-accent bg-accent-subtle pl-3.5" : "pl-4",
  );
  if (agent === null)
    return (
      <div
        className={cn(base, draggable && "cursor-grab hover:bg-hover")}
        draggable={draggable}
        onDragStart={(e) => {
          e.dataTransfer.setData(DRAG_TYPE, JSON.stringify({ kind: "task", id: task.id }));
          e.dataTransfer.effectAllowed = "copy";
        }}
        data-testid={`dispatch-${task.id}`}
        title={draggable ? "Drag onto a worker to give them this task" : undefined}
      >
        {content}
      </div>
    );
  return (
    <button
      type="button"
      onClick={() => onPick(agent)}
      className={cn(base, "cursor-pointer outline-none hover:bg-hover focus-visible:bg-hover", selected && "hover:bg-accent-subtle")}
      data-testid={`dispatch-${task.id}`}
    >
      {content}
    </button>
  );
}

// The left rail: the dispatcher's latest calls, then the queue, filtered by task class.
export function Dispatcher({ assigned, waiting, selected, draggable, onPick, className }: Props) {
  const [cls, setCls] = useState<TaskInfo["cls"] | null>(null);
  const counts = new Map<TaskInfo["cls"], number>();
  for (const r of waiting) counts.set(r.task.cls, (counts.get(r.task.cls) ?? 0) + 1);
  const keep = (r: DispatchRow) => cls === null || r.task.cls === cls;
  const shownWaiting = waiting.filter(keep);
  const filters: { value: TaskInfo["cls"] | null; label: string; count: number }[] = [
    { value: null, label: "All", count: waiting.length },
    ...[...counts.entries()].sort((a, b) => b[1] - a[1]).map(([value, count]) => ({ value, label: CLASS_LABEL[value], count })),
  ];
  return (
    <aside aria-label="Dispatcher" className={cn("flex w-[280px] shrink-0 flex-col border-r border-line bg-page", className)} data-testid="dispatcher">
      <PanelHeader title="Dispatcher" meta={`${waiting.length} queued`} />
      <div className="flex shrink-0 flex-wrap gap-1 border-b border-line-subtle px-4 py-2.5" role="group" aria-label="Task class">
        {filters.map((f) => {
          const on = f.value === cls;
          return (
            <button
              key={f.label}
              type="button"
              aria-pressed={on}
              onClick={() => setCls(f.value)}
              className="cursor-pointer rounded-full outline-none focus-visible:shadow-focus"
            >
              <Badge tone={on ? "inverse" : "outline"} className={cn(!on && "hover:border-line-strong hover:text-fg")}>
                {f.label} {f.count}
              </Badge>
            </button>
          );
        })}
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto">
        {assigned.filter(keep).map((r) => (
          <Row key={`a-${r.task.id}`} row={r} selected={r.agent === selected} draggable={false} onPick={onPick} />
        ))}
        {shownWaiting.slice(0, SHOWN).map((r) => (
          <Row key={`w-${r.task.id}`} row={r} selected={false} draggable={draggable} onPick={onPick} />
        ))}
        {shownWaiting.length > SHOWN && (
          <p className="px-4 py-3 type-mono-12 text-fg-tertiary">and {shownWaiting.length - SHOWN} more waiting</p>
        )}
        {assigned.length === 0 && waiting.length === 0 && (
          <p className="px-4 py-3 type-body-13 text-fg-tertiary">No task has come in yet.</p>
        )}
      </div>
    </aside>
  );
}
