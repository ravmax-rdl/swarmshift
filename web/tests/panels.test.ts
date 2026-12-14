import { expect, test } from "bun:test";
import type { AssignEvent, FlagEvent, ForecastEvent, KpiEvent } from "../src/log/types";
import {
  describeOverride,
  fifoBaseline,
  flagDetail,
  flagRows,
  flowCaption,
  flowCurve,
  forecastClasses,
  forecastSeries,
  kpiTiles,
  type ModelsManifest,
  modelRows,
  reasonFor,
  sparkPoints,
  thresholdCurve,
  tunedCaption,
  tunedRows,
} from "../src/panels/model";
import { assign, flag, forecast, kpi } from "./fixtures";

const swarmshift = assign(
  "T9",
  "W01",
  1_000,
  {
    "P.putaway": 0.9407,
    "s.putaway": 17.92,
    "theta.putaway": 4.5,
    "P.replenish": 0.9307,
    "s.replenish": 5.4986,
    "theta.replenish": 1.5,
    "P.pick": 0.97,
    "s.pick": 30,
    "theta.pick": 5,
  },
  "Putaway · 16 waiting · oldest 4 min · P 0.94",
) as AssignEvent;

test("Swarmshift's scores become one class per P, s and theta, sorted by P", () => {
  const reason = reasonFor(swarmshift, "putaway");
  expect(reason.kind).toBe("threshold");
  if (reason.kind !== "threshold") return;
  expect(reason.classes.map((c) => [c.cls, c.p, c.s, c.theta, c.chosen])).toEqual([
    ["pick", 0.97, 30, 5, false],
    ["putaway", 0.9407, 17.92, 4.5, true],
    ["replenish", 0.9307, 5.4986, 1.5, false],
  ]);
  expect(reason.text).toBe("Putaway · 16 waiting · oldest 4 min · P 0.94");
});

test("other policies give their score rows as logged, and FIFO none", () => {
  const hungarian = reasonFor(
    assign("T1", "W01", 0, { cost: 87.5, travel_s: 7.5 }, "Hungarian · cost 88 s") as AssignEvent,
    null,
  );
  expect(hungarian).toEqual({
    kind: "scores",
    text: "Hungarian · cost 88 s",
    rows: [
      { name: "cost", value: 87.5 },
      { name: "travel_s", value: 7.5 },
    ],
  });
  const fifo = reasonFor(assign("T1", "W01", 0, {}, "FIFO · oldest") as AssignEvent, null);
  expect(fifo).toEqual({ kind: "scores", text: "FIFO · oldest", rows: [] });
});

test("the threshold curve is s²/(s²+θ²), a half at s = θ", () => {
  const curve = thresholdCurve(4, 12, 12);
  expect(curve).toHaveLength(13);
  expect(curve[0]).toEqual({ s: 0, p: 0 });
  expect(curve[4]).toEqual({ s: 4, p: 0.5 });
  expect(curve[12]!.p).toBeCloseTo(144 / 160, 10);
});

test("KPI tiles read the shift so far against FIFO on the same seed, with the targets' goals", () => {
  const run = kpi(600_000, {
    idle_while_queued_ms: 108 * 60_000,
    blocked_ms: 30 * 60_000,
    orders_on_time: 30,
    orders_late: 10,
    wrong_location_picks: null,
  }) as KpiEvent;
  const fifo = kpi(600_000, {
    idle_while_queued_ms: 180 * 60_000,
    blocked_ms: 20 * 60_000,
    orders_on_time: 25,
    orders_late: 15,
    wrong_location_picks: 4,
  }) as KpiEvent;
  expect(kpiTiles(run, fifo).map((t) => [t.key, t.value, t.unit, t.delta, t.better, t.goal])).toEqual([
    ["idle", "108", "min", "−40%", true, "goal −20%"],
    ["blocked", "30", "min", "+50%", false, "goal −30%"],
    ["on_time", "75.0", "%", "+12.5 pts", true, "goal +5 pts"],
    ["wrong", "n/a", "", null, null, "goal −50%"],
  ]);
});

test("without a FIFO run, or before any truck leaves, a tile says so", () => {
  const tiles = kpiTiles(kpi(0, { orders_on_time: 0, orders_late: 0 }) as KpiEvent, null);
  expect(tiles.every((t) => t.delta === null)).toBe(true);
  expect(tiles.find((t) => t.key === "on_time")?.note).toBe("No truck has left yet");
  expect(kpiTiles(null, null).every((t) => t.value === "n/a")).toBe(true);
});

test("a sparkline runs over the KPI events up to now", () => {
  const series = [
    kpi(0, { blocked_ms: 0 }),
    kpi(60_000, { blocked_ms: 5 * 60_000 }),
    kpi(120_000, { blocked_ms: 9 * 60_000 }),
  ] as KpiEvent[];
  expect(sparkPoints(series, "blocked", 90_000)).toEqual([
    { t: 0, v: 0 },
    { t: 60_000, v: 5 },
  ]);
});

test("overrides read as the supervisor wrote them", () => {
  expect(describeOverride({ t: "06:10", type: "reassign", task: "T1", worker: "W02" })).toBe("06:10 give T1 to W02");
  expect(describeOverride({ t: "07:00", type: "send_vehicle", vehicle: "R1", to: "D2" })).toBe("07:00 send R1 to D2");
  expect(describeOverride({ t: "07:00", type: "mystery" })).toBe("07:00 mystery");
});

test("the forecast strip's series: each tick's forecast and baseline, and the actual once its horizon has passed", () => {
  const forecasts = [forecast(0, 4, 5), forecast(300_000, 6, 2), forecast(600_000, 3, 1)].map(
    (e) => e as ForecastEvent,
  );
  const series = forecastSeries(forecasts, "pick", 2_000_000);
  expect(series.map((p) => [p.t, p.predicted, p.baseline])).toEqual([
    [0, 4, 1],
    [300_000, 6, 1],
    [600_000, 3, 1],
  ]);
  expect(series.map((p) => p.actual)).toEqual([5, null, null]); // 0 + 30 min <= now; the others not yet
  expect(forecastClasses(forecasts)).toEqual(["pick", "unload"]);
});

test("an anomaly panel row says who fired, the hint and the count", () => {
  const rows = flagRows(
    [
      flag(600_000, "A03.s07.R2", { rule: true, model: true, score: 0.71, hint: "A05.s01.L1" }),
      flag(900_000, "A04.s02.L1", { rule: false, model: true, score: 0.66, hint: null, count: null }),
    ].map((e) => e as FlagEvent),
    "06:00",
  );
  expect(rows[0]).toEqual({
    time: "06:10:00",
    sku: "SKU1",
    location: "A03.s07.R2",
    by: "rule and model (0.71)",
    hint: "A05.s01.L1",
    count: "CC0001",
  });
  expect(rows[1]!.by).toBe("model (0.66)");
  expect([rows[1]!.hint, rows[1]!.count]).toEqual([null, null]);
  expect(flagDetail(rows[0]!)).toBe("rule and model (0.71) · picks go to A05.s01.L1 · count CC0001");
  expect(flagDetail(rows[1]!)).toBe("model (0.66) · no other face known · no count queued");
});

const manifest = {
  kept: ["forecaster"],
  forecaster: { mae: 1.2, baseline_mae: 1.5, passes: true },
  task_times: { mae_s: 40, standard_mae_s: 35, passes: false },
  anomaly: {
    passes: true,
    test: {
      anomalies: 50,
      scans: 1000,
      rule: { found: 20, flagged: 30, precision: 0.67, recall: 0.4 },
      model: { found: 25, flagged: 60, precision: 0.42, recall: 0.5 },
      both: { found: 35, flagged: 80, precision: 0.44, recall: 0.7 },
    },
  },
  tuned: {
    params: { k_star: 2, xi: 1.6 },
    defaults: { k_star: 3, xi: 1.0 },
    passes: false,
    check: { seeds: "102-111", best: 1.7, defaults: 1.65 },
    trials: 200,
  },
  verdicts: {
    forecaster: { kept: true, reason: "kept: less blocked time on 9 of 10 seeds" },
    task_times: { kept: false, reason: "dropped: it failed its offline test" },
  },
  flow_density: {
    scenario: "peak",
    levels: [1, 2, 3],
    aisle_hours: [5, 4, 2],
    picks_per_hour: [40, 70, 75],
    k_measured: 3,
  },
} as unknown as ModelsManifest;

test("the models card: each model's offline test and verdict", () => {
  const rows = modelRows(manifest);
  expect(rows.map((r) => [r.name, r.kept])).toEqual([
    ["forecaster", true],
    ["task_times", false],
    ["anomaly", false],
    ["tuned", false],
  ]);
  expect(rows[0]!.offline).toBe("MAE 1.2 against 1.5 for the last hour's average");
  expect(rows[1]!.offline).toBe("MAE 40.0 s against 35.0 s for standard times");
  expect(rows[2]!.offline).toBe("finds 35 of 50 with the rule, the rule alone 20");
  expect(rows[3]!.offline).toBe("1.700 against 1.650 for the defaults on seeds 102-111");
  expect(rows[0]!.verdict).toBe("kept: less blocked time on 9 of 10 seeds");
  expect(rows[2]!.verdict).toBe("not judged yet: run swarmshift keep");
});

test("tuned values beside the defaults, only where they moved", () => {
  expect(tunedRows(manifest)).toEqual([
    { name: "k_star", tuned: "2", default: "3" },
    { name: "xi", tuned: "1.60", default: "1.00" },
  ]);
  expect(tunedRows({} as ModelsManifest)).toEqual([]);
});

test("the tuned table says which values runs use", () => {
  expect(tunedCaption({ ...manifest, kept: ["tuned"] })).toBe("Runs use the tuned values.");
  expect(tunedCaption({ ...manifest, kept: ["anomaly"] })).toBe(
    "Runs use the defaults, as swarmshift keep dropped the tuning.",
  );
});

test("the flow card's points and the measured and tuned caps", () => {
  expect(flowCurve(manifest)).toEqual({
    scenario: "peak",
    points: [
      { people: 1, picksPerHour: 40 },
      { people: 2, picksPerHour: 70 },
      { people: 3, picksPerHour: 75 },
    ],
    kMeasured: 3,
    kCap: 3,
    capTuned: false,
  });
  expect(flowCurve({} as ModelsManifest)).toBeNull();
});

test("the flow card's cap is the one runs use: tuned only when the tuning was kept", () => {
  const dropped = flowCurve(manifest)!;
  expect(flowCaption(dropped)).toBe(
    "Flow peaks at 3 people; runs cap an aisle at k* = 3, the default, as the tuning was dropped. In simulation, synthetic data.",
  );
  const kept = flowCurve({ ...manifest, kept: ["tuned"] } as ModelsManifest)!;
  expect([kept.kCap, kept.capTuned]).toEqual([2, true]);
  expect(flowCaption(kept)).toContain("runs cap an aisle at k* = 2, as tuned.");
});

test("the KPI tiles compare a run with FIFO on its seed when only the models it named differ", () => {
  const run = { scenario: "peak", policy: "swarmshift", seed: 0 };
  expect(fifoBaseline("peak-swarmshift-0", run)).toBe("peak-fifo-0");
  // Run from the form with the models unticked, or named outright: FIFO uses none either way.
  expect(fifoBaseline("peak-swarmshift-0-k0", run)).toBe("peak-fifo-0");
  expect(fifoBaseline("peak-swarmshift-0-kaf", run)).toBe("peak-fifo-0");
  // A changed workload (orders, absence, overrides) is not FIFO's run.
  expect(fifoBaseline("peak-swarmshift-0-o130", run)).toBeNull();
  expect(fifoBaseline("peak-swarmshift-0-o130-k0", run)).toBeNull();
  expect(fifoBaseline("peak-swarmshift-0-x1a2b3c4d", run)).toBeNull();
  expect(fifoBaseline("peak-fifo-0", { ...run, policy: "fifo" })).toBeNull();
  expect(fifoBaseline(undefined, run)).toBeNull();
});
