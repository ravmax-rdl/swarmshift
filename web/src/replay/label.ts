// The replay header's words for a run: what it changed from its scenario, and who is on
// the floor.
import type { RunParams } from "../log/types";
import type { Timeline } from "./timeline";

// " · orders 130% · 15% absent · 20% scans missing · task times 80% · staff 120% ·
// 2 overrides", or "" for a run with the scenario's own settings. An imported run says
// " · orders from orders.csv". Older logs lack the newer fields.
export function runNotes(params: RunParams | null | undefined): string {
  if (params == null) return "";
  const notes: string[] = [];
  if (params.orders_pct !== 100) notes.push(`orders ${params.orders_pct}%`);
  if (params.orders_file)
    notes.push(`orders from ${params.orders_file.split("#")[0]}`);
  if (params.absent_pct != null) notes.push(`${params.absent_pct}% absent`);
  if (params.scans_missing_pct != null)
    notes.push(`${params.scans_missing_pct}% scans missing`);
  if (params.task_time_pct != null)
    notes.push(`task times ${params.task_time_pct}%`);
  if (params.staff_pct != null) notes.push(`staff ${params.staff_pct}%`);
  const overrides = params.overrides?.length ?? 0;
  if (overrides)
    notes.push(`${overrides} override${overrides === 1 ? "" : "s"}`);
  return notes.map((n) => ` · ${n}`).join("");
}

// "31 agents · 3 absent": the absent aren't on the floor, so they aren't counted in it.
export function agentCount(
  timeline: Pick<Timeline, "agents" | "absent">,
): string {
  const absent = timeline.agents.filter((a) => timeline.absent(a)).length;
  const present = `${timeline.agents.length - absent} agents`;
  return absent ? `${present} · ${absent} absent` : present;
}
