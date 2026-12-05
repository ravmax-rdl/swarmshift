import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableRow } from "@/components/ui/table";
import { cn } from "@/lib/utils";
import type { AgentInfo } from "../log/types";
import { formatClock } from "../replay/clock";
import type { FloorState } from "../replay/floorstate";
import type { Timeline } from "../replay/timeline";
import { reasonFor, type ThresholdClass, thresholdCurve } from "./model";

interface Props {
  agents: AgentInfo[];
  shiftStart: string;
  floor: FloorState;
  timeline: Timeline;
  agent: string | null;
  tMs: number;
  onPick(agent: string | null): void;
}

const CW = 150;
const CH = 40;

// One class's threshold curve P(s) = s²/(s²+θ²) on a shared stimulus scale, with the
// worker's point on it; small multiples, so every row reads the same way.
function Curve({ c, sMax }: { c: ThresholdClass; sMax: number }) {
  const x = (s: number) => 2 + (Math.min(s, sMax) / sMax) * (CW - 4);
  const y = (p: number) => CH - 3 - p * (CH - 6);
  const line = thresholdCurve(c.theta, sMax, 40)
    .map((pt) => `${x(pt.s)},${y(pt.p)}`)
    .join(" ");
  return (
    <svg
      width={CW}
      height={CH}
      role="img"
      aria-label={`${c.cls}: stimulus ${c.s.toFixed(1)}, threshold ${c.theta.toFixed(1)}`}
    >
      <line x1={2} x2={CW - 2} y1={y(0.5)} y2={y(0.5)} stroke="#262626" />
      <line x1={x(c.theta)} x2={x(c.theta)} y1={2} y2={CH - 2} stroke="#3e3e3e" />
      <polyline
        points={line}
        fill="none"
        stroke={c.chosen ? "#e6e6e6" : "#6e6e6e"}
        strokeWidth={2}
        strokeLinecap="round"
      />
      <circle cx={x(c.s)} cy={y(c.p)} r={4} fill={c.chosen ? "#8ab4ff" : "#a3a3a3"} stroke="#101010" strokeWidth={2} />
    </svg>
  );
}

// Who is driving a vehicle at a time, so clicking a forklift explains its driver.
function personFor(agent: string, agents: AgentInfo[], timeline: Timeline, tMs: number): string {
  if (agents.find((a) => a.id === agent)?.kind === "picker") return agent;
  return agents.find((a) => a.kind === "picker" && timeline.ridingAt(a.id, tMs) === agent)?.id ?? agent;
}

// Why a worker got their latest task, from the scores the policy logged with it.
export function ReasonCard({ agents, shiftStart, floor, timeline, agent, tMs, onPick }: Props) {
  const people = agents.filter((a) => a.kind === "picker" && a.absent !== true);
  const who = agent ? personFor(agent, agents, timeline, tMs) : null;
  const parked = who !== null && agents.find((a) => a.id === who)?.kind !== "picker";
  const assign = who ? floor.assignAt(who, tMs) : null;
  const task = assign ? floor.tasks.get(assign.task) : undefined;
  const reason = assign ? reasonFor(assign, task?.cls ?? null) : null;
  const sMax =
    reason?.kind === "threshold" ? Math.max(1, ...reason.classes.flatMap((c) => [c.s * 1.1, c.theta * 3])) : 1;
  return (
    <Card data-testid="reason-card">
      <CardHeader>
        <CardTitle>Why this task</CardTitle>
        <select
          aria-label="Worker"
          value={who ?? ""}
          onChange={(e) => onPick(e.target.value || null)}
          className="h-6 text-[11px]"
        >
          <option value="">Pick a worker</option>
          {people.map((p) => (
            <option key={p.id} value={p.id}>
              {p.id} · {p.group ?? p.kind}
            </option>
          ))}
        </select>
      </CardHeader>
      <CardContent className="flex flex-col gap-2 text-xs">
        {!who && <p>Click a worker on the floor, or pick one, to see why they got their task.</p>}
        {parked && <p>Nobody is driving {who} now.</p>}
        {who && !parked && !assign && <p>{who} has had no task yet.</p>}
        {assign && (
          <>
            <p className="text-foreground" data-testid="reason-task">
              {formatClock(shiftStart, assign.t).slice(0, 5)} · {who} got {assign.task}
              {task && ` (${task.cls})`}
            </p>
            <p data-testid="reason-text">{assign.reason}</p>
          </>
        )}
        {reason?.kind === "threshold" && (
          <>
            <Table>
              <TableBody>
                {reason.classes.map((c) => (
                  <TableRow key={c.cls} className={cn(c.chosen && "bg-muted/60")} data-testid={`reason-class-${c.cls}`}>
                    <TableCell className={cn("pl-0", c.chosen && "text-foreground")}>
                      {c.cls}
                      <div className="text-[10px] text-muted-foreground tabular-nums">
                        P {c.p.toFixed(2)} · s {c.s.toFixed(1)} · θ {c.theta.toFixed(1)}
                      </div>
                    </TableCell>
                    <TableCell className="pr-0">
                      <Curve c={c} sMax={sMax} />
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <p className="text-[11px]">
              P is the chance the worker takes up a class: its stimulus s against their threshold θ (the vertical line).
              Past θ, P passes a half and climbs toward 1. Doing a class lowers θ for it; the others rise.
            </p>
          </>
        )}
        {reason?.kind === "scores" && reason.rows.length > 0 && (
          <Table>
            <TableBody>
              {reason.rows.map((r) => (
                <TableRow key={r.name}>
                  <TableCell className="pl-0">{r.name}</TableCell>
                  <TableCell className="pr-0 text-right text-foreground">
                    {r.value.toLocaleString("en-US", { maximumFractionDigits: 2 })}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </CardContent>
    </Card>
  );
}
