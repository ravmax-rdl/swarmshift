import { expect, test } from "bun:test";
import type { AssignEvent, KpiEvent } from "../src/log/types";
import { describeOverride, kpiCells, reasonFor, sparkPoints, thresholdCurve } from "../src/panels/model";
import { assign, kpi } from "./fixtures";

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

test("the KPI strip shows the KPIs so far, n/a where the log has none", () => {
  const cells = kpiCells(
    kpi(600_000, {
      idle_while_queued_ms: 125 * 60_000,
      blocked_ms: 30 * 60_000,
      orders_on_time: 30,
      orders_late: 10,
      wrong_location_picks: null,
      tasks_done: 40,
      tasks_waiting: 7,
    }) as KpiEvent,
  );
  expect(cells.map((c) => [c.key, c.value])).toEqual([
    ["idle_while_queued_ms", "125 min"],
    ["blocked_ms", "30 min"],
    ["on_time", "75.0%"],
    ["wrong_location_picks", "n/a"],
    ["tasks", "40 done · 7 waiting"],
  ]);
  expect(kpiCells(null).every((c) => c.value === "n/a")).toBe(true);
  const noTrucks = kpiCells(kpi(0, { orders_on_time: 0, orders_late: 0 }) as KpiEvent);
  expect(noTrucks.find((c) => c.key === "on_time")?.value).toBe("no truck yet");
});

test("a sparkline runs over the KPI events up to now", () => {
  const series = [
    kpi(0, { blocked_ms: 0 }),
    kpi(60_000, { blocked_ms: 5 }),
    kpi(120_000, { blocked_ms: 9 }),
  ] as KpiEvent[];
  expect(sparkPoints(series, "blocked_ms", 90_000)).toEqual([
    { t: 0, v: 0 },
    { t: 60_000, v: 5 },
  ]);
});

test("overrides read as the supervisor wrote them", () => {
  expect(describeOverride({ t: "06:10", type: "reassign", task: "T1", worker: "W02" })).toBe("06:10 give T1 to W02");
  expect(describeOverride({ t: "07:00", type: "send_vehicle", vehicle: "R1", to: "D2" })).toBe("07:00 send R1 to D2");
  expect(describeOverride({ t: "07:00", type: "mystery" })).toBe("07:00 mystery");
});
