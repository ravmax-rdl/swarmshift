import { expect, test } from "bun:test";
import {
  boardRows,
  boardViews,
  comparedMetrics,
  formatChange,
  formatStat,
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
  expect(["base", "task_times_80", "staff_120", "other"].map(variantLabel)).toEqual([
    "",
    "task times 80%",
    "staffing 120%",
    "other",
  ]);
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
