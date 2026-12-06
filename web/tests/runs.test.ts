import { expect, test } from "bun:test";
import type { RunHeader } from "../src/log/types";
import { currentRun, fetchOptions, requestRun, waitForApi, waitForRun } from "../src/runs";

type Call = { url: string; init?: RequestInit };
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const noSleep = async () => {};

// Replies are consumed in order; the last one repeats.
function scripted(replies: (() => Response)[]) {
  const calls: Call[] = [];
  const fetchFn = async (url: string, init?: RequestInit) => {
    calls.push({ url, init });
    const reply = replies[Math.min(calls.length - 1, replies.length - 1)];
    if (!reply) throw new Error("no scripted reply");
    return reply();
  };
  return { calls, fetchFn };
}

const job = (status: string, extra: object = {}) =>
  json({ id: "j1", run_id: "tiny-fifo-7-o130", status, error: null, ...extra });

test("requestRun posts the run as JSON and returns the job", async () => {
  const { calls, fetchFn } = scripted([() => job("queued", {})]);
  const got = await requestRun("https://api.test", { scenario: "tiny", policy: "fifo", seed: 7, orders_pct: 130 }, fetchFn);
  expect(got.id).toBe("j1");
  const [call] = calls;
  expect(call?.url).toBe("https://api.test/api/runs");
  expect(call?.init?.method).toBe("POST");
  expect(JSON.parse(String(call?.init?.body))).toEqual({ scenario: "tiny", policy: "fifo", seed: 7, orders_pct: 130 });
});

test("requestRun passes on the server's reason when it refuses", async () => {
  const { fetchFn } = scripted([() => json({ detail: "busy: try again in a minute" }, 429)]);
  const req = { scenario: "tiny", policy: "fifo", seed: 0, orders_pct: 100 };
  await expect(requestRun("", req, fetchFn)).rejects.toThrow("busy: try again in a minute");
});

test("requestRun names the field a validation refusal is about", async () => {
  const detail = [{ loc: ["body", "seed"], msg: "Input should be less than or equal to 999" }];
  const { fetchFn } = scripted([() => json({ detail }, 422)]);
  const req = { scenario: "tiny", policy: "fifo", seed: 1000, orders_pct: 100 };
  await expect(requestRun("", req, fetchFn)).rejects.toThrow("seed: Input should be less than or equal to 999");
});

test("requestRun explains a refusal it cannot read", async () => {
  const { fetchFn } = scripted([() => json({ detail: 42 }, 422)]);
  const req = { scenario: "tiny", policy: "fifo", seed: 0, orders_pct: 100 };
  await expect(requestRun("", req, fetchFn)).rejects.toThrow("The server refused this run (HTTP 422)");
});

test("waitForRun polls until the job is done and returns its run id", async () => {
  const { calls, fetchFn } = scripted([() => job("queued"), () => job("running"), () => job("done")]);
  expect(await waitForRun("", "j1", { fetchFn, sleep: noSleep })).toBe("tiny-fifo-7-o130");
  expect(calls.map((c) => c.url)).toEqual(["/api/jobs/j1", "/api/jobs/j1", "/api/jobs/j1"]);
});

test("waitForRun reports a failed run's error", async () => {
  const { fetchFn } = scripted([() => job("failed", { error: "boom" })]);
  await expect(waitForRun("", "j1", { fetchFn, sleep: noSleep })).rejects.toThrow("boom");
});

test("waitForRun gives up after its last poll", async () => {
  const { calls, fetchFn } = scripted([() => job("running")]);
  await expect(waitForRun("", "j1", { fetchFn, sleep: noSleep, maxPolls: 3 })).rejects.toThrow("still running");
  expect(calls.length).toBe(3);
});

test("waitForApi keeps asking until the server wakes", async () => {
  const { calls, fetchFn } = scripted([() => json({}, 503), () => json({}, 503), () => json({ status: "ok" })]);
  expect(await waitForApi("https://api.test", { fetchFn, sleep: noSleep, attempts: 5 })).toBe(true);
  expect(calls.length).toBe(3);
});

test("waitForApi stops after its attempts", async () => {
  const { calls, fetchFn } = scripted([() => json({}, 503)]);
  expect(await waitForApi("https://api.test", { fetchFn, sleep: noSleep, attempts: 4 })).toBe(false);
  expect(calls.length).toBe(4);
});

test("fetchOptions returns null when the API has no run options", async () => {
  const { fetchFn } = scripted([() => json({}, 404)]);
  expect(await fetchOptions("", fetchFn)).toBeNull();
});

test("currentRun starts the form from the run on screen", () => {
  const header = {
    run: { scenario: "tiny", policy: "greedy", seed: 3 },
    params: { orders_pct: 130, policy: null, absent_pct: 15, scans_missing_pct: null, overrides: null },
  } as unknown as RunHeader;
  expect(currentRun(header)).toEqual({
    scenario: "tiny",
    policy: "greedy",
    seed: 3,
    orders_pct: 130,
    absent_pct: 15,
    scans_missing_pct: null,
    models: [],
  });
  const old = { run: header.run, params: { orders_pct: 100, policy: null } } as unknown as RunHeader;
  expect(currentRun(old)).toMatchObject({ orders_pct: 100, absent_pct: null, scans_missing_pct: null, models: [] });
});

test("a run whose header names no models used none, so its request asks for none, not the kept ones", () => {
  const header = { run: { scenario: "peak", policy: "swarmshift", seed: 0 }, params: null } as unknown as RunHeader;
  expect(currentRun(header).models).toEqual([]);
});

test("currentRun carries the models the run used, so a branch repeats them", () => {
  const header = {
    run: { scenario: "peak", policy: "swarmshift", seed: 0 },
    params: { orders_pct: 100, policy: null, models: ["anomaly", "task_times"] },
  } as unknown as RunHeader;
  expect(currentRun(header).models).toEqual(["anomaly", "task_times"]);
  const off = { ...header, params: { ...header.params, models: [] } } as unknown as RunHeader;
  expect(currentRun(off).models).toEqual([]);
});

test("a run asked with its models off sends an empty list; the kept ones send none", async () => {
  const { fetchFn, calls } = scripted([() => json({ id: "j", run_id: "r", status: "queued", error: null })]);
  await requestRun("", { scenario: "tiny", policy: "fifo", seed: 0, orders_pct: 100, models: [] }, fetchFn);
  await requestRun("", { scenario: "tiny", policy: "fifo", seed: 0, orders_pct: 100, models: null }, fetchFn);
  expect(JSON.parse(String(calls[0]!.init!.body)).models).toEqual([]);
  expect("models" in JSON.parse(String(calls[1]!.init!.body))).toBe(false);
});

test("requestRun leaves out the shares it keeps from the scenario", async () => {
  // An API from before 1.4.0 refuses fields it doesn't know, null or not.
  const { calls, fetchFn } = scripted([() => job("queued", {})]);
  const req = { scenario: "tiny", policy: "fifo", seed: 7, orders_pct: 100, absent_pct: null, scans_missing_pct: 20 };
  await requestRun("https://api.test", req, fetchFn);
  expect(JSON.parse(String(calls[0]?.init?.body))).toEqual({
    scenario: "tiny",
    policy: "fifo",
    seed: 7,
    orders_pct: 100,
    scans_missing_pct: 20,
  });
});
