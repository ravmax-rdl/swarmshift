import { expect, test } from "bun:test";
import {
  boardRows,
  boardViews,
  comparedMetrics,
  formatChange,
  formatStat,
  seedChanges,
  seedPoints,
  variantLabel,
} from "../src/board/model";
import type { GridSummary } from "../src/grid/types";
import { loadSummary } from "../src/source";

const stats = (mean: number, sd: number | null = 1) => ({ mean, sd, min: mean - 1, max: mean + 1, n: 2 });

function summary(): GridSummary {
  const cell = (scenario: string, policy: string, idle: number, onTime: number | null) => ({
    suite: "main",
    scenario,
    variant: "base",
    policy,
    seeds: [0, 1],
    stats: { idle_min: stats(idle), on_time_share: onTime === null ? null : stats(onTime, 0.01) },
  });
  const comparison = (
    scenario: string,
    policy: string,
    metric: string,
    change: number | null,
    unit: "relative" | "points",
  ) => ({
    suite: "main",
    scenario,
    variant: "base",
    policy,
    metric,
    fifo_mean: 1,
    policy_mean: 1,
    change,
    unit,
    better_seeds: 2,
    seeds: 2,
  });
  const run = (scenario: string, policy: string, seed: number, idle: number | null) => ({
    id: `${scenario}-${policy}-${seed}`,
    suite: "main",
    scenario,
    variant: "base",
    policy,
    seed,
    params_hash: "0",
    metrics: { idle_min: idle },
  });
  return {
    version: "1.0.0",
    label: "In simulation, synthetic data: not a measured saving on a real floor.",
    suite: "main",
    command: "swarmshift grid --suite main --seeds 0-1",
    metrics: {
      idle_min: { label: "Idle while work waits (KPI 1)", unit: "min", better: "lower", points: false },
      on_time_share: { label: "Orders on their truck (KPI 3)", unit: "share", better: "higher", points: true },
    },
    cells: [
      cell("normal", "fifo", 100, 0.9),
      cell("normal", "swarmshift", 80, 0.95),
      cell("peak", "fifo", 3623.0755, 0.5541),
      cell("peak", "swarmshift", 2890.8263, null),
    ],
    comparisons: [
      comparison("peak", "swarmshift", "idle_min", -0.2021, "relative"),
      comparison("peak", "swarmshift", "on_time_share", 6.27, "points"),
      comparison("normal", "swarmshift", "idle_min", null, "relative"),
    ],
    runs: [
      run("peak", "fifo", 0, 3600),
      run("peak", "fifo", 1, 3650),
      run("peak", "swarmshift", 0, 2900),
      run("peak", "swarmshift", 1, null),
    ],
    targets: [],
  };
}

test("the board lists scenarios and policies in the summary's order", () => {
  const s = summary();
  expect(boardViews(s).map((v) => v.scenario)).toEqual(["normal", "peak"]);
  expect(boardRows(s, "peak", "base").map((r) => r.policy)).toEqual(["fifo", "swarmshift"]);
  expect(comparedMetrics(s)).toEqual(["idle_min", "on_time_share"]);
});

test("each row carries its stats and its comparison with FIFO", () => {
  const [fifo, ss] = boardRows(summary(), "peak", "base");
  expect(fifo!.cells.idle_min!.comparison).toBeNull();
  expect(ss!.cells.idle_min!.comparison?.change).toBe(-0.2021);
  expect(ss!.cells.on_time_share!.stats).toBeNull();
});

test("stats print in their unit, shares as percentages", () => {
  const { metrics } = summary();
  expect(formatStat(stats(3623.0755), metrics.idle_min!)).toBe("3,623 min");
  expect(formatStat(stats(0.5541), metrics.on_time_share!)).toBe("55.4%");
  expect(formatStat(null, metrics.idle_min!)).toBe("n/a");
});

test("changes print as percentages or points, n/a when FIFO's mean is 0", () => {
  const s = summary();
  const [idle, onTime, zero] = s.comparisons;
  expect(formatChange(idle!)).toBe("-20.2%");
  expect(formatChange(onTime!)).toBe("+6.3 pts");
  expect(formatChange(zero!)).toBe("n/a");
});

test("seed points carry one dot per seed and policy with a value", () => {
  const points = seedPoints(summary(), "peak", "base", "idle_min");
  expect(points.map((p) => [p.policy, p.seed, p.value])).toEqual([
    ["fifo", 0, 3600],
    ["fifo", 1, 3650],
    ["swarmshift", 0, 2900],
  ]);
});

test("sensitivity variants have plain names", () => {
  expect(["base", "task_times_80", "staff_120", "other"].map((v) => variantLabel(v))).toEqual([
    "",
    "task times 80%",
    "staffing 120%",
    "other",
  ]);
});

test("ablation variants are named for the model they switch off", () => {
  const names = ["base", "no_anomaly", "no_forecaster", "no_task_times", "untuned", "rules_only"];
  expect(names.map((v) => variantLabel(v, "ablation"))).toEqual([
    "all four models",
    "without the anomaly detector",
    "without the forecaster",
    "without the task-time model",
    "untuned",
    "rules only",
  ]);
});

function ablation(): GridSummary {
  const s = summary();
  const cell = (variant: string, policy: string, idle: number) => ({
    suite: "ablation",
    scenario: "peak",
    variant,
    policy,
    seeds: [0, 1],
    stats: { idle_min: stats(idle), on_time_share: null },
  });
  return {
    ...s,
    suite: "ablation",
    cells: [cell("base", "fifo", 100), cell("base", "swarmshift", 70), cell("untuned", "swarmshift", 80)],
    comparisons: s.comparisons.map((c) => ({ ...c, suite: "ablation", scenario: "peak" })).slice(0, 1),
    runs: [{ ...s.runs[0]!, suite: "ablation", scenario: "peak", variant: "untuned", policy: "swarmshift" }],
    targets: [],
  };
}

test("the ablation board shows each scenario once, a row per variant", () => {
  const s = ablation();
  expect(boardViews(s)).toEqual([{ scenario: "peak", variant: "*" }]);
  expect(boardRows(s, "peak", "*").map((r) => r.label)).toEqual([
    "fifo",
    "swarmshift, all four models",
    "swarmshift, untuned",
  ]);
  expect(seedPoints(s, "peak", "*", "idle_min").map((p) => p.policy)).toEqual(["swarmshift, untuned"]);
});

test("the main board's rows are labelled by policy", () => {
  expect(boardRows(summary(), "peak", "base").map((r) => r.label)).toEqual(
    boardRows(summary(), "peak", "base").map((r) => r.policy),
  );
});

test("the summary comes from the API when it answers, else next to the viewer", async () => {
  const asked: string[] = [];
  const fetchFn = async (url: string) => {
    asked.push(url);
    return url.endsWith("sensitivity.json") ? new Response("nope", { status: 404 }) : Response.json(summary());
  };
  expect((await loadSummary("api", "https://api", "main", fetchFn))?.suite).toBe("main");
  expect((await loadSummary("static", "", "main", fetchFn))?.suite).toBe("main");
  expect(await loadSummary("static", "", "sensitivity", fetchFn)).toBeNull();
  expect(asked).toEqual(["https://api/api/summary/main", "runs/summary.json", "runs/sensitivity.json"]);
});

test("a target's seeds: Swarmshift's change against FIFO on the same seed, and whether it is better", () => {
  const s = summary();
  s.runs.push(
    { id: "peak-fifo-2", suite: "main", scenario: "peak", variant: "base", policy: "fifo", seed: 2, params_hash: "0", metrics: { idle_min: 100, on_time_share: 0.5 } },
    { id: "peak-swarmshift-2", suite: "main", scenario: "peak", variant: "base", policy: "swarmshift", seed: 2, params_hash: "0", metrics: { idle_min: 110, on_time_share: 0.56 } },
  );
  s.runs[0]!.metrics.on_time_share = 0.5;
  s.runs[2]!.metrics.on_time_share = 0.45;
  expect(seedChanges(s, "idle_min")).toEqual([
    { seed: 0, change: (2900 - 3600) / 3600, better: true },
    { seed: 2, change: 0.1, better: false },
  ]); // seed 1 has no Swarmshift value
  const points = seedChanges(s, "on_time_share");
  expect(points.map((p) => [p.seed, p.better])).toEqual([
    [0, false],
    [2, true],
  ]);
  expect(points[1]!.change).toBeCloseTo(6, 9); // shares change in points
});
