import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Field, Select } from "@/components/ui/field";
import { Segmented } from "@/components/ui/segmented";
import { type Override } from "../branch";
import { RunStatus } from "../controls/RunStatus";
import type { DragItem } from "../floor/draw";
import type { AgentInfo, LogLayout } from "../log/types";
import { CLASS_LABEL } from "../replay/feed";
import type { FloorState } from "../replay/floorstate";
import { describeOverride } from "./model";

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

// Figma's "Try another call": branch the run from the paused moment. Drag a waiting task from
// the dispatcher onto a worker, or a vehicle onto a dock, or pick them here; the run server
// simulates the rest of the shift with that supervisor override, and the branch then plays
// beside this run.
export function BranchPanel(props: Props) {
  const { agents, layout, floor, tMs, playing, refused, proposal, status, error } = props;
  const vehicles = agents.filter((a) => a.kind !== "picker");
  const [mode, setMode] = useState<"task" | "vehicle">("task");
  const [pick, setPick] = useState({ task: "", worker: "", vehicle: "", node: "" });
  // A drop on the floor proposes directly: show it in the pickers.
  useEffect(() => {
    const o = proposal?.override;
    if (!o) return;
    if (o.type === "reassign") {
      setMode("task");
      setPick((p) => ({ ...p, task: o.task ?? "", worker: o.worker ?? "" }));
    } else if (o.type === "send_vehicle") {
      setMode("vehicle");
      setPick((p) => ({ ...p, vehicle: o.vehicle ?? "", node: o.to ?? "" }));
    }
  }, [proposal]);
  const choose = (next: Partial<typeof pick>) => {
    const p = { ...pick, ...next };
    setPick(p);
    if (mode === "task" && p.task && p.worker) props.onPropose({ kind: "task", id: p.task }, p.worker);
    else if (mode === "vehicle" && p.vehicle && p.node) props.onPropose({ kind: "vehicle", id: p.vehicle }, p.node);
    else props.onCancel();
  };
  const waiting = floor.waitingTasks(tMs).filter((k) => k.visible < tMs);
  const people = agents.filter((a) => a.kind === "picker" && a.absent !== true);
  const places = layout.nodes.filter((n) => n.kind === "dock" || n.kind === "staging" || n.kind === "parking");

  if (refused) return <p className="p-4 type-body-13 text-fg-secondary" data-testid="branch">{refused}</p>;
  return (
    <div className="flex flex-col gap-3 p-4" data-testid="branch">
      {playing && !proposal ? (
        <p className="type-body-13 text-fg-secondary">Pause the replay to branch it from this moment.</p>
      ) : (
        <>
          <p className="type-body-13 text-fg-secondary">
            Drag a waiting task onto a worker, or a vehicle onto a dock. Or pick them below.
          </p>
          {vehicles.length > 0 && (
            <Segmented
              label="What to change"
              value={mode}
              segments={[
                { value: "task", label: "Give a task" },
                { value: "vehicle", label: "Send a vehicle" },
              ]}
              onChange={(m) => {
                setMode(m);
                props.onCancel();
              }}
              className="self-start"
            />
          )}
          {mode === "task" ? (
            <>
              <Field label="Task to give">
                {(id) => (
                  <Select id={id} value={pick.task} onChange={(e) => choose({ task: e.target.value })}>
                    <option value="">{waiting.length ? "Pick a waiting task" : "No task is waiting now"}</option>
                    {waiting.map((k) => (
                      <option key={k.id} value={k.id}>
                        {k.id} · {CLASS_LABEL[k.cls]}
                        {k.node ? ` · ${k.node}` : ""}
                      </option>
                    ))}
                  </Select>
                )}
              </Field>
              <Field label="Worker to give it to">
                {(id) => (
                  <Select id={id} value={pick.worker} onChange={(e) => choose({ worker: e.target.value })}>
                    <option value="">Pick a worker</option>
                    {people.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.id} · {p.group ?? p.kind}
                      </option>
                    ))}
                  </Select>
                )}
              </Field>
            </>
          ) : (
            <>
              <Field label="Vehicle to send">
                {(id) => (
                  <Select id={id} value={pick.vehicle} onChange={(e) => choose({ vehicle: e.target.value })}>
                    <option value="">Pick a vehicle</option>
                    {vehicles.map((v) => (
                      <option key={v.id} value={v.id}>
                        {v.id} · {v.kind.replace("_", " ")}
                      </option>
                    ))}
                  </Select>
                )}
              </Field>
              <Field label="Where to send it">
                {(id) => (
                  <Select id={id} value={pick.node} onChange={(e) => choose({ node: e.target.value })}>
                    <option value="">Pick a dock, lane or bay</option>
                    {places.map((n) => (
                      <option key={n.id} value={n.id}>
                        {n.id} · {n.kind}
                      </option>
                    ))}
                  </Select>
                )}
              </Field>
            </>
          )}
          {proposal && (
            <p className="type-body-13 text-fg" data-testid="branch-proposal">
              {describeOverride(proposal.override)}, then simulate the rest of the shift.
            </p>
          )}
          <Button variant="accent" size="md" className="w-full" onClick={props.onConfirm} disabled={!proposal || status !== null}>
            Simulate the rest of the shift
          </Button>
          {status && <RunStatus state={status.startsWith("Queued") ? "queued" : "running"}>{status}</RunStatus>}
        </>
      )}
      {error && (
        <p className="type-body-13 text-fg-danger" data-testid="branch-error">
          {error}
        </p>
      )}
    </div>
  );
}
