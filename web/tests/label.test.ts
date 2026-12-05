import { expect, test } from "bun:test";
import type { RunParams } from "../src/log/types";
import { agentCount, runNotes } from "../src/replay/label";

const plain: RunParams = {
  orders_pct: 100,
  policy: null,
  absent_pct: null,
  scans_missing_pct: null,
  overrides: null,
  orders_file: null,
  task_time_pct: null,
  staff_pct: null,
  models: null,
  model_files: null,
};

test("a run with the scenario's own settings adds nothing to its label", () => {
  expect(runNotes(plain)).toBe("");
  expect(runNotes(null)).toBe("");
  expect(runNotes({ orders_pct: 100, policy: null } as RunParams)).toBe(""); // a 1.2.0 log
});

test("the label names what the run changed", () => {
  const override = {
    t: "06:30",
    type: "reassign",
    task: "T0042",
    worker: "W05",
  };
  const params = {
    ...plain,
    orders_pct: 130,
    absent_pct: 15,
    scans_missing_pct: 0,
    overrides: [override, override],
  };
  expect(runNotes(params)).toBe(
    " · orders 130% · 15% absent · 0% scans missing · 2 overrides",
  );
  expect(runNotes({ ...plain, overrides: [override] })).toBe(" · 1 override");
});

test("the agent count leaves out the absent and says how many", () => {
  const agents = ["W01", "W02", "W03", "RT1"];
  const tl = { agents, absent: (a: string) => a === "W02" };
  expect(agentCount(tl)).toBe("3 agents · 1 absent");
  expect(agentCount({ agents, absent: () => false })).toBe("4 agents");
});

test("an imported orders file is named in the label", () => {
  expect(runNotes({ ...plain, orders_file: "orders.csv#1a2b3c4d" })).toBe(
    " · orders from orders.csv",
  );
});

test("scaled task times and staffing are named in the label", () => {
  expect(runNotes({ ...plain, task_time_pct: 80, staff_pct: 120 })).toBe(
    " · task times 80% · staff 120%",
  );
});
