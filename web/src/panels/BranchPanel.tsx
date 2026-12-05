import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { describeOverride } from "./model";
import type { DragItem } from "../floor/draw";
import type { AgentInfo, LogLayout } from "../log/types";
import type { FloorState } from "../replay/floorstate";
import { DRAG_TYPE, type Override } from "../branch";

export interface Proposal {
  override: Override;
  atMs: number;
}

interface Props {
  agents: AgentInfo[];
  layout: LogLayout;
  floor: FloorState;
  tMs: number;
  playing: boolean;
  refused: string | null; // why this run can't be branched, if it can't
  proposal: Proposal | null;
  status: string | null;
  error: string | null;
  onPropose(item: DragItem, target: string): void; // a worker for a task, a node for a vehicle
  onConfirm(): void;
  onCancel(): void;
}

const SHOWN = 24; // waiting tasks listed; the oldest first

function Chip({ item, label, enabled }: { item: DragItem; label: string; enabled: boolean }) {
  return (
    <span
      draggable={enabled}
      onDragStart={(e) => {
        e.dataTransfer.setData(DRAG_TYPE, JSON.stringify(item));
        e.dataTransfer.effectAllowed = "copy";
      }}
      className={
        enabled
          ? "cursor-grab rounded-md border border-input px-1.5 py-0.5 text-[11px] text-foreground hover:border-foreground"
          : "rounded-md border border-border px-1.5 py-0.5 text-[11px] opacity-50"
      }
      data-testid={`chip-${item.id}`}
    >
      {label}
    </span>
  );
}

// Branch the run from the paused moment: drag a waiting task onto a worker or a vehicle onto
// a dock, or pick them here, and the run server simulates the rest of the shift with that
// supervisor override. The branch then plays beside this run.
export function BranchPanel(props: Props) {
  const { agents, layout, floor, tMs, playing, refused, proposal, status, error } = props;
  const [task, setTask] = useState("");
  const [worker, setWorker] = useState("");
  const [vehicle, setVehicle] = useState("");
  const [node, setNode] = useState("");
  const waiting = floor.waitingTasks(tMs).filter((k) => k.visible < tMs);
  const people = agents.filter((a) => a.kind === "picker" && a.absent !== true);
  const vehicles = agents.filter((a) => a.kind !== "picker");
  const places = layout.nodes.filter((n) => n.kind === "dock" || n.kind === "staging" || n.kind === "parking");
  const paused = !playing;
  return (
    <Card data-testid="branch">
      <CardHeader>
        <CardTitle>Try another call</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-2 text-xs">
        {refused ? (
          <p>{refused}</p>
        ) : proposal ? (
          <div className="flex flex-col gap-2" data-testid="branch-proposal">
            <p className="text-foreground">
              {describeOverride(proposal.override)}, then simulate the rest of the shift?
            </p>
            <div className="flex gap-2">
              <Button size="sm" onClick={props.onConfirm} disabled={status !== null}>
                Run branch
              </Button>
              <Button size="sm" variant="outline" onClick={props.onCancel} disabled={status !== null}>
                Cancel
              </Button>
            </div>
            {status && <p role="status">{status}…</p>}
          </div>
        ) : !paused ? (
          <p>Pause the replay to branch it from this moment.</p>
        ) : (
          <>
            <p>Drag a waiting task onto a worker, or a vehicle onto a dock. Or pick them below.</p>
            <div className="flex flex-wrap gap-1" data-testid="branch-tasks">
              {waiting.length === 0 && <span>No task is waiting in the WMS now.</span>}
              {waiting.slice(0, SHOWN).map((k) => (
                <Chip key={k.id} item={{ kind: "task", id: k.id }} label={`${k.id} · ${k.cls}`} enabled={paused} />
              ))}
              {waiting.length > SHOWN && <span>and {waiting.length - SHOWN} more</span>}
            </div>
            {vehicles.length > 0 && (
              <div className="flex flex-wrap gap-1">
                {vehicles.map((v) => (
                  <Chip
                    key={v.id}
                    item={{ kind: "vehicle", id: v.id }}
                    label={`${v.id} · ${v.kind.replace("_", " ")}`}
                    enabled={paused}
                  />
                ))}
              </div>
            )}
            <div className="flex flex-wrap items-center gap-2">
              <select aria-label="Task to give" value={task} onChange={(e) => setTask(e.target.value)}>
                <option value="">Task…</option>
                {waiting.map((k) => (
                  <option key={k.id} value={k.id}>
                    {k.id} · {k.cls}
                  </option>
                ))}
              </select>
              <select aria-label="Worker to give it to" value={worker} onChange={(e) => setWorker(e.target.value)}>
                <option value="">Worker…</option>
                {people.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.id}
                  </option>
                ))}
              </select>
              <Button
                size="sm"
                variant="outline"
                disabled={!task || !worker}
                onClick={() => props.onPropose({ kind: "task", id: task }, worker)}
              >
                Give
              </Button>
            </div>
            {vehicles.length > 0 && (
              <div className="flex flex-wrap items-center gap-2">
                <select aria-label="Vehicle to send" value={vehicle} onChange={(e) => setVehicle(e.target.value)}>
                  <option value="">Vehicle…</option>
                  {vehicles.map((v) => (
                    <option key={v.id} value={v.id}>
                      {v.id}
                    </option>
                  ))}
                </select>
                <select aria-label="Where to send it" value={node} onChange={(e) => setNode(e.target.value)}>
                  <option value="">To…</option>
                  {places.map((n) => (
                    <option key={n.id} value={n.id}>
                      {n.id} · {n.kind}
                    </option>
                  ))}
                </select>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={!vehicle || !node}
                  onClick={() => props.onPropose({ kind: "vehicle", id: vehicle }, node)}
                >
                  Send
                </Button>
              </div>
            )}
          </>
        )}
        {error && (
          <p className="text-bad" data-testid="branch-error">
            {error}
          </p>
        )}
      </CardContent>
    </Card>
  );
}
